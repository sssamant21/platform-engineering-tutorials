# Count words without printing the message

Run `python3 importer.py` and `python3 -m unittest -v` from this directory. On Windows use `py -3` instead of `python3`. Python 3.11 or later is enough.

| Repetitions | UTF-8 bytes | Words |
|---:|---:|---:|
| 1 | 8 | 2 |
| 100 | 800 | 200 |

Trace [importer.py](importer.py). The trailing space counts as a byte. It separates consecutive words when the sample repeats. The program measures decoding and splitting, then prints three numbers. The original message stays out of the output.

- Compare the counts with the table. Timing varies between runs. For a repeatable test, [test_importer.py](test_importer.py) supplies two clock readings and expects their difference.
- Try `"é".encode()`. One character occupies two UTF-8 bytes. The input limit is measured in bytes.
- Try 4,096 and 4,097 bytes. Only the latter exceeds the limit. A real file reader should limit its read to 4,097 bytes before calling this function.

The eight tests use invented data. The exercise defines a word as a group of non-whitespace characters. It measures one local operation and gives no performance guarantee.

[Chapter 110](../110-python-production-security-performance-reliability-capstone.md)
