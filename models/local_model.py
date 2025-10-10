"""
Local model stub implementation.

This module provides placeholder implementations for local model inference.
Replace these stubs with actual model loading and inference logic.

Supported approaches:
- Load models via transformers (Hugging Face)
- Load GGUF models via llama.cpp
- Load ONNX models via onnxruntime
- Connect to local inference servers (vLLM, TGI, Ollama)
"""

import asyncio
from typing import Any, AsyncGenerator, Optional


async def generate_local(
    prompt: str,
    model_hint: Optional[str] = None,
    **kwargs
) -> str:
    """
    Generate text using a local model.

    Args:
        prompt: Input prompt for text generation.
        model_hint: Optional model path or identifier.
        **kwargs: Additional parameters (temperature, max_tokens, etc.)

    Returns:
        Generated text string.

    TODO: Implement local model inference. Options:
        1. Load model via transformers:
           ```python
           from transformers import AutoTokenizer, AutoModelForCausalLM
           tokenizer = AutoTokenizer.from_pretrained(model_hint or "gpt2")
           model = AutoModelForCausalLM.from_pretrained(model_hint or "gpt2")
           inputs = tokenizer(prompt, return_tensors="pt")
           outputs = model.generate(**inputs, max_length=kwargs.get("max_tokens", 100))
           return tokenizer.decode(outputs[0], skip_special_tokens=True)
           ```

        2. Use llama-cpp-python:
           ```python
           from llama_cpp import Llama
           model = Llama(model_path=model_hint or "models/default.gguf")
           output = model(prompt, max_tokens=kwargs.get("max_tokens", 100))
           return output['choices'][0]['text']
           ```

        3. Connect to local inference server (Ollama):
           ```python
           import httpx
           async with httpx.AsyncClient() as client:
               response = await client.post(
                   "http://localhost:11434/api/generate",
                   json={
                       "model": model_hint or "llama2",
                       "prompt": prompt,
                       "stream": False
                   }
               )
               return response.json()["response"]
           ```
    """
    # Stub implementation: echo back the prompt with a prefix
    await asyncio.sleep(0.1)  # Simulate processing time
    return f"[Local Model Response] You said: '{prompt}' (This is a stub. Implement local model inference here.)"


async def stream_local(
    prompt: str,
    model_hint: Optional[str] = None,
    **kwargs
) -> AsyncGenerator[str, None]:
    """
    Stream text generation using a local model.

    Args:
        prompt: Input prompt for text generation.
        model_hint: Optional model path or identifier.
        **kwargs: Additional parameters.

    Yields:
        Text chunks as they are generated.

    TODO: Implement streaming inference. Options:
        1. Stream via transformers with TextIteratorStreamer:
           ```python
           from transformers import AutoTokenizer, AutoModelForCausalLM, TextIteratorStreamer
           from threading import Thread

           tokenizer = AutoTokenizer.from_pretrained(model_hint or "gpt2")
           model = AutoModelForCausalLM.from_pretrained(model_hint or "gpt2")
           inputs = tokenizer(prompt, return_tensors="pt")

           streamer = TextIteratorStreamer(tokenizer, skip_special_tokens=True)
           generation_kwargs = dict(inputs, streamer=streamer, max_length=100)

           thread = Thread(target=model.generate, kwargs=generation_kwargs)
           thread.start()

           for text in streamer:
               yield text

           thread.join()
           ```

        2. Stream from Ollama:
           ```python
           import httpx
           async with httpx.AsyncClient() as client:
               async with client.stream(
                   "POST",
                   "http://localhost:11434/api/generate",
                   json={"model": model_hint or "llama2", "prompt": prompt}
               ) as response:
                   async for line in response.aiter_lines():
                       if line:
                           data = json.loads(line)
                           yield data.get("response", "")
           ```
    """
    # Stub implementation: yield prompt in chunks
    words = prompt.split()[:10]  # Take first 10 words
    for word in words:
        await asyncio.sleep(0.05)  # Simulate streaming delay
        yield f"{word} "

    yield "\n[Stub streaming complete]"
