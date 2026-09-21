"""
Celery tasks for distributed processing.

This module defines asynchronous tasks for agent orchestration,
model inference, and data processing.

PERFORMANCE NOTES:
- Celery tasks run in worker processes, not the event loop
- Blocking I/O in tasks is acceptable as workers handle concurrency via processes
- async/await is useful for I/O-bound operations within a single task
- For CPU-bound work, rely on Celery's process-based parallelism

BLOCKING CALL ANALYSIS:
1. run_writer_team() - BLOCKING: Calls to LLM APIs (network I/O)
   - Tradeoff: Using async would allow concurrent requests within one task
   - Decision: Added async version for scenarios requiring parallelism

2. JSON serialization/deserialization - BLOCKING but fast (< 1ms typically)
   - Tradeoff: Converting to async adds overhead without benefit
   - Decision: Keep synchronous

3. String operations - BLOCKING but fast
   - Tradeoff: Async overhead >> operation time
   - Decision: Keep synchronous

4. State updates (self.update_state) - BLOCKING: Redis write
   - Tradeoff: Async would prevent blocking during progress updates
   - Decision: Keep synchronous - state updates are infrequent and fast
"""

import time
import asyncio
from typing import Dict, Any, List, Optional
from celery import Celery, Task
from celery.utils.log import get_task_logger

logger = get_task_logger(__name__)

# Initialize Celery app
app = Celery(
    'hybrid-lab-workers',
    broker='redis://localhost:6379/0',
    backend='redis://localhost:6379/0'
)

# Configure Celery
app.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='UTC',
    enable_utc=True,
    # Performance tuning
    worker_prefetch_multiplier=1,  # Reduce prefetch for long-running tasks
    task_acks_late=True,  # Ensure reliability for long tasks
    task_track_started=True,  # Enable progress tracking
)


@app.task(name='workers.tasks.process_agent_run')
def process_agent_run(run_id: str, config: dict) -> dict:
    """
    Process an agent run asynchronously.

    BLOCKING CALLS:
    - Future: Agent initialization (fast, in-memory)
    - Future: LLM API calls (slow, network I/O - consider async version)
    - Future: Result serialization (fast, CPU-bound)

    Args:
        run_id: Unique identifier for the run.
        config: Configuration dictionary for the agent run.

    Returns:
        Result dictionary with run outputs and metadata.
    """
    # TODO: Implement agent run processing
    logger.info(f"Processing run {run_id} with config: {config}")

    # Placeholder for agent invocation
    result = {
        "run_id": run_id,
        "status": "completed",
        "outputs": {},
        "metrics": {
            "duration_seconds": 0,
            "tokens_used": 0
        }
    }

    return result


@app.task(name='workers.tasks.run_inference')
def run_inference(model_id: str, inputs: dict) -> dict:
    """
    Run model inference asynchronously.

    BLOCKING CALLS:
    - Model loading (slow, I/O + memory allocation)
    - Inference computation (slow, CPU/GPU-bound)
    - Result serialization (fast)

    TRADEOFF: Model inference is CPU/GPU-bound, not I/O-bound.
    async/await would not improve performance. Instead, use:
    - Multiple worker processes for parallelism
    - GPU batching for throughput
    - Model caching to reduce loading overhead

    Args:
        model_id: Identifier for the model to use.
        inputs: Input data for inference.

    Returns:
        Inference results.
    """
    # TODO: Implement model inference
    logger.info(f"Running inference with model {model_id}")
    return {
        "model_id": model_id,
        "outputs": {},
        "confidence": 0.0
    }


@app.task(name='workers.tasks.process_data')
def process_data(data_id: str, operations: list) -> dict:
    """
    Process data with specified operations.

    BLOCKING CALLS:
    - File I/O (slow, disk-bound)
    - Data transformations (variable, CPU-bound)
    - Database writes (slow, network I/O)

    OPTIMIZATION: For large datasets, consider:
    - Chunking data and processing in parallel tasks
    - Using async file I/O (aiofiles) for concurrent reads
    - Streaming results instead of loading all into memory

    Args:
        data_id: Identifier for the data to process.
        operations: List of operations to apply.

    Returns:
        Processing results.
    """
    # TODO: Implement data processing pipeline
    logger.info(f"Processing data {data_id} with operations: {operations}")
    return {
        "data_id": data_id,
        "status": "processed",
        "output_location": ""
    }


@app.task(name='workers.tasks.health_check')
def health_check() -> dict:
    """
    Worker health check task.

    BLOCKING: None (pure computation, < 1ms)

    Returns:
        Health status information.
    """
    return {
        "status": "healthy",
        "worker": "hybrid-lab-worker"
    }


@app.task(name='workers.tasks.run_writer_team_task', bind=True)
def run_writer_team_task(self, input_json: dict) -> dict:
    """
    Run the writer team workflow asynchronously.

    This task invokes the two-agent AutoGen workflow (ResearcherAgent + WriterAgent)
    to research a topic and write a story draft.

    BLOCKING CALLS:
    1. run_writer_team() - Calls stub (fast) or LLM APIs (slow, 1-30s per request)
    2. self.update_state() - Redis write (fast, < 10ms)
    3. JSON serialization - Fast (< 1ms)

    TRADEOFF ANALYSIS:
    - Current: Synchronous execution, simple code, blocks worker process
    - Alternative: Async execution, allows concurrent LLM requests, more complex
    - Decision: Keep synchronous for simplicity. Celery's process model handles
      concurrency across tasks. For high throughput, scale workers horizontally.

    OPTIMIZATION OPPORTUNITIES:
    - For batch requests: Use run_writer_team_batch_task() instead
    - For progress tracking: Task reports state via self.update_state()
    - For retries: Configure task.retry() with exponential backoff

    Args:
        input_json: Task input dictionary with:
            - topic: str - The topic to research and write about
            - num_facts: int (optional) - Number of facts to generate (default: 3)
            - style: str (optional) - Writing style (default: "creative")

    Returns:
        Result dictionary containing:
            - draft: str - The story draft
            - logs: List[str] - Conversation logs
            - facts: List[str] - Research facts
            - metadata: Dict - Execution metadata

    Example:
        task = run_writer_team_task.delay({"topic": "space", "num_facts": 5})
        result = task.get()  # Wait for completion
    """
    start_time = time.time()

    try:
        # Import here to avoid circular dependencies
        from agents.autogen_adapter import run_writer_team

        logger.info(f"Starting writer team task: {input_json.get('topic', 'N/A')}")

        # Update task state to indicate processing
        # BLOCKING: Redis write (~5-10ms)
        self.update_state(
            state='PROCESSING',
            meta={
                'status': 'Running writer team workflow',
                'progress': 0,
                'stage': 'initialization'
            }
        )

        # BLOCKING: Main execution (stub: <1ms, real LLM: 5-30s)
        # This is where most time is spent when using real LLMs
        result = run_writer_team(input_json)

        # Add task metadata
        result['task_id'] = self.request.id
        result['metadata']['task_status'] = 'SUCCESS'
        result['metadata']['execution_time'] = time.time() - start_time

        logger.info(f"Writer team task completed in {result['metadata']['execution_time']:.2f}s")

        return result

    except Exception as e:
        # Update task state on error
        logger.error(f"Writer team task failed: {str(e)}")
        self.update_state(
            state='FAILURE',
            meta={'error': str(e), 'execution_time': time.time() - start_time}
        )
        raise


@app.task(name='workers.tasks.run_writer_team_batch_task', bind=True)
def run_writer_team_batch_task(
    self,
    batch_inputs: List[Dict[str, Any]],
    parallel: bool = False
) -> List[Dict[str, Any]]:
    """
    Run writer team workflow on a batch of inputs.

    BLOCKING CALLS:
    - Multiple run_writer_team() calls
    - Each call: 5-30s with real LLMs

    OPTIMIZATION STRATEGIES:
    1. Sequential (parallel=False):
       - Processes one at a time
       - Predictable resource usage
       - Total time: N * avg_time
       - Best for: Small batches, resource-constrained workers

    2. Parallel (parallel=True):
       - Uses asyncio for concurrent execution
       - Higher throughput
       - Total time: max(individual_times) + overhead
       - Best for: I/O-bound operations (LLM API calls)
       - Caution: May hit API rate limits

    TRADEOFF:
    - Sequential: Simple, safe, slower
    - Parallel: Complex, faster, may exhaust resources or hit rate limits
    - Recommendation: Use parallel=True for <10 items, scale workers for larger batches

    Args:
        batch_inputs: List of input dictionaries for writer team
        parallel: If True, execute in parallel using asyncio

    Returns:
        List of result dictionaries, one per input

    Example:
        # Sequential processing
        inputs = [{"topic": "AI"}, {"topic": "ML"}, {"topic": "DL"}]
        results = run_writer_team_batch_task.delay(inputs, parallel=False).get()

        # Parallel processing (faster but more resource-intensive)
        results = run_writer_team_batch_task.delay(inputs, parallel=True).get()
    """
    start_time = time.time()
    results = []

    try:
        logger.info(f"Starting batch task: {len(batch_inputs)} items, parallel={parallel}")

        if parallel:
            # Use asyncio for concurrent execution
            # TRADEOFF: Faster but may hit rate limits or exhaust resources
            results = _run_batch_parallel(self, batch_inputs)
        else:
            # Sequential execution
            # TRADEOFF: Slower but predictable and safe
            results = _run_batch_sequential(self, batch_inputs)

        total_time = time.time() - start_time
        logger.info(f"Batch task completed: {len(results)} items in {total_time:.2f}s")

        return results

    except Exception as e:
        logger.error(f"Batch task failed: {str(e)}")
        self.update_state(
            state='FAILURE',
            meta={'error': str(e), 'completed': len(results), 'total': len(batch_inputs)}
        )
        raise


def _run_batch_sequential(task: Task, batch_inputs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Run batch sequentially (blocking, one at a time).

    BLOCKING: Entire function blocks until all items processed
    TIME: O(N * avg_item_time)

    Args:
        task: Celery task instance for progress updates
        batch_inputs: List of inputs

    Returns:
        List of results
    """
    from agents.autogen_adapter import run_writer_team

    results = []
    total = len(batch_inputs)

    for idx, input_data in enumerate(batch_inputs):
        # Update progress
        task.update_state(
            state='PROCESSING',
            meta={
                'status': f'Processing item {idx + 1}/{total}',
                'progress': int((idx / total) * 100),
                'completed': idx,
                'total': total
            }
        )

        # BLOCKING: Process one item
        result = run_writer_team(input_data)
        results.append(result)

    return results


def _run_batch_parallel(task: Task, batch_inputs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Run batch in parallel using asyncio (non-blocking within task).

    BLOCKING: Worker process blocks, but items execute concurrently
    TIME: O(max(item_times)) + scheduling overhead

    TRADEOFF: Faster overall, but:
    - Higher memory usage (all items in flight)
    - May hit API rate limits
    - More complex error handling
    - Requires async-compatible libraries

    Args:
        task: Celery task instance for progress updates
        batch_inputs: List of inputs

    Returns:
        List of results
    """
    # Use asyncio.run() to execute async batch processing
    # Note: This still blocks the worker, but allows concurrent I/O
    return asyncio.run(_run_batch_async(task, batch_inputs))


async def _run_batch_async(task: Task, batch_inputs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Async implementation of batch processing.

    Uses asyncio.gather() for concurrent execution. When using real LLMs
    with async HTTP clients (aiohttp), this enables true concurrency for
    I/O-bound operations.

    CURRENT LIMITATION: run_writer_team() is synchronous
    FUTURE: Create async version (run_writer_team_async) using aiohttp

    Args:
        task: Celery task instance
        batch_inputs: List of inputs

    Returns:
        List of results
    """
    from agents.autogen_adapter import run_writer_team

    async def process_one(idx: int, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process one item asynchronously.

        CURRENT: Wraps sync function in executor
        FUTURE: Call async run_writer_team_async() directly
        """
        loop = asyncio.get_event_loop()

        # Run blocking function in thread pool to avoid blocking event loop
        # TRADEOFF: Adds thread overhead but maintains async pattern
        result = await loop.run_in_executor(None, run_writer_team, input_data)

        # Update progress (runs in executor to avoid blocking)
        total = len(batch_inputs)
        await loop.run_in_executor(
            None,
            task.update_state,
            'PROCESSING',
            {
                'status': f'Completed item {idx + 1}/{total}',
                'progress': int(((idx + 1) / total) * 100),
                'completed': idx + 1,
                'total': total
            }
        )

        return result

    # Execute all items concurrently
    # BLOCKING at this level: waits for all to complete
    # NON-BLOCKING within: items execute concurrently
    tasks = [process_one(idx, input_data) for idx, input_data in enumerate(batch_inputs)]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    # Filter out exceptions (or handle them appropriately)
    # In production, you might want to return partial results with error info
    valid_results = [r for r in results if not isinstance(r, Exception)]

    if len(valid_results) < len(results):
        logger.warning(f"Batch processing: {len(results) - len(valid_results)} items failed")

    return valid_results


@app.task(name='workers.tasks.simulate_large_job', bind=True)
def simulate_large_job(
    self,
    num_items: int = 10,
    item_delay_ms: int = 100,
    simulate_errors: bool = False
) -> Dict[str, Any]:
    """
    Simulate a large job for testing and profiling.

    This task helps test worker performance, progress tracking, and
    error handling under realistic conditions.

    BLOCKING CALLS:
    - time.sleep() - Simulates I/O delays (e.g., API calls)
    - self.update_state() - Progress updates to Redis

    Args:
        num_items: Number of items to process
        item_delay_ms: Delay per item in milliseconds (simulates API latency)
        simulate_errors: If True, randomly fail some items

    Returns:
        Summary statistics

    Example:
        # Simulate processing 100 items with 200ms delay each
        result = simulate_large_job.delay(100, 200).get()
    """
    import random

    start_time = time.time()
    processed = 0
    failed = 0

    logger.info(f"Starting large job simulation: {num_items} items, {item_delay_ms}ms delay")

    for i in range(num_items):
        # Update progress every 10% or every item for small jobs
        if i % max(1, num_items // 10) == 0:
            self.update_state(
                state='PROCESSING',
                meta={
                    'status': f'Processing item {i + 1}/{num_items}',
                    'progress': int((i / num_items) * 100),
                    'processed': processed,
                    'failed': failed
                }
            )

        # Simulate blocking I/O (e.g., API call)
        time.sleep(item_delay_ms / 1000.0)

        # Simulate random errors
        if simulate_errors and random.random() < 0.1:  # 10% error rate
            failed += 1
            logger.warning(f"Simulated error on item {i}")
        else:
            processed += 1

    total_time = time.time() - start_time

    result = {
        'total_items': num_items,
        'processed': processed,
        'failed': failed,
        'total_time': total_time,
        'avg_time_per_item': total_time / num_items if num_items > 0 else 0,
        'items_per_second': num_items / total_time if total_time > 0 else 0
    }

    logger.info(f"Large job completed: {processed}/{num_items} in {total_time:.2f}s "
                f"({result['items_per_second']:.2f} items/s)")

    return result
