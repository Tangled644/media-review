## A PySide6 GUI for speeding up media review. Currently provides 2 tools.

#### 1. Filtering videos.
Choose a source directory, review directory. On source, the media player will try to play all videos within. Choose Next, Review, Delete to keep, move to review folder, move to recycle bin.

Supports undo, moves queued, only done on confirm.

#### 2. Visually diff-ing videos.
Requires ffmpeg, either via PATH or included as a python package. Uses ffmpeg's blend to display pixel similarities between 2 videos.

Requires videos of identical frame size, writes to temp, deleted on new video selection or clean exit. 

#### To run:

run media_tools.py.
or build it with pyinstaller media_tools.spec and run the exe.