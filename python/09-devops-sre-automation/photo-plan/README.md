# Plan a photo archive

Run `python3 organizer.py` from this folder, or `py -3 organizer.py` on Windows. Use Python 3.11 or later. No photos or extra packages are needed.

```text
lake.jpg -> 2024-02/lake.jpg
park.png -> 2024-03/park.png
Remaining moves after simulation: 0
```

Start at the bottom of [organizer.py](organizer.py). Each pair supplies a relative name and a calendar date. The code treats names as case-sensitive strings and uses forward slashes on all platforms.

1. `plan` checks each path and date. The first seven characters of a validated date identify its month.
2. Each destination can belong to only one photo. If a destination already appears as another source, the plan stops. Try `park/a.jpg` and `beach/a.jpg` with the same date.
3. `preview` builds a new list in memory. The original stays unchanged. Calling `plan` twice with the original list gives the same proposed moves. Calling it on the preview gives no moves because the names are already organized.

Run `python3 -m unittest -v` to check the [eight tests](test_organizer.py). Add one for the same filename taken in two different months. Expect two different destinations.

This exercise never reads or moves actual photos. It cannot detect files outside the supplied list, operating system naming rules or symbolic links. Keep it as a simulation.

[Back to Chapter 090](../090-python-devops-sre-automation-production-capstone.md)
