"""Measure the work on small UTF-8 messages. Return metadata only."""
from time import perf_counter_ns

MAX_BYTES = 4096


def summarize(data, clock=perf_counter_ns):
    if not isinstance(data, bytes):
        raise TypeError("Expected bytes")
    if len(data) > MAX_BYTES:
        raise ValueError("Input too large")
    start = clock()
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("Invalid UTF-8") from None
    words = len(text.split())
    return {"bytes": len(data), "words": words, "elapsed_ns": clock() - start}


if __name__ == "__main__":
    for repeats in (1, 100):
        print(summarize(b"one two " * repeats))
