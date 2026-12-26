import os
import sys

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QFontDatabase, QKeySequence, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from send2trash import send2trash

from media_review.transcode_compare import TranscodeCancelled, TranscodeCompare

VIDEO_EXTENSIONS = frozenset(
    {
        ".avi",
        ".m4v",
        ".mkv",
        ".mov",
        ".mp4",
        ".mpeg",
        ".ogv",
        ".webm",
        ".wmv",
    }
)


class MainWindow(QTabWidget):
    def __init__(self):
        super().__init__()
        self.filterTab = QVBoxLayout()
        self._defaultExplorerDirectory = os.getcwd()

        self._filterInputPath: str = ""
        self._filterOutputPath: str = ""
        self.filterPathDisplay = QLabel("Select a folder to begin...")
        self.setWindowTitle("Media Review Tool")

        # Video Filter for keep / discard tab.
        video_picker = QWidget()
        self._filterActionList = []
        self._filterVideoList = []
        self._filterVideoIndex = 0

        # Top File Bar
        explorer_bar = QHBoxLayout()
        explorer_bar.setAlignment(Qt.AlignmentFlag.AlignTop)
        explorer_bar.setContentsMargins(0, 0, 0, 0)
        explorer_bar.addWidget(self.filterPathDisplay)

        rev_explorer = QPushButton("Set Review Folder...")
        rev_explorer.setMaximumWidth(150)
        rev_explorer.clicked.connect(self._setFilterReviewPath)
        explorer_bar.addWidget(rev_explorer)

        explorer = QPushButton("Open Source Folder...")
        explorer.setMaximumWidth(150)
        explorer.clicked.connect(self._setFilterFolderPath)
        explorer_bar.addWidget(explorer)

        self.filterTab.addLayout(explorer_bar)

        # Video display + control bar
        video_layout = QHBoxLayout()
        self._videoPlayer = QMediaPlayer(loops=-1)
        self._audioOutput = QAudioOutput(self)
        self._videoPlayer.setAudioOutput(self._audioOutput)
        self._audioOutput.setVolume(0.5)
        self._videoOutputWidget = QVideoWidget()
        self._videoOutputWidget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._videoOutputWidget.setContentsMargins(0, 0, 0, 0)
        self._videoPlayer.setVideoOutput(self._videoOutputWidget)
        video_layout.addWidget(self._videoOutputWidget, 1)

        control_bar = QVBoxLayout()

        pause = QPushButton("Play/Pause")
        pause.clicked.connect(self._playPauseFilter)
        pauseShortCut = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        pauseShortCut.activated.connect(self._playPauseFilter)
        control_bar.addWidget(pause)

        twiceSpeed = QPushButton("2x Speed")
        twiceSpeed.clicked.connect(self._doublePlayBackFilterSpeed)
        twiceSpeedShortcut = QShortcut(QKeySequence(Qt.Key.Key_Up), self)
        twiceSpeedShortcut.activated.connect(self._doublePlayBackFilterSpeed)
        control_bar.addWidget(twiceSpeed)

        halfSpeed = QPushButton("1/2x Speed")
        halfSpeed.clicked.connect(self._halfPlayBackFilterSpeed)
        halfSpeedShortcut = QShortcut(QKeySequence(Qt.Key.Key_Down), self)
        halfSpeedShortcut.activated.connect(self._halfPlayBackFilterSpeed)
        control_bar.addWidget(halfSpeed)

        resetSpeed = QPushButton("Reset Speed")
        resetSpeed.clicked.connect(lambda: self._videoPlayer.setPlaybackRate(1))
        control_bar.addWidget(resetSpeed)

        seekBack = QPushButton("-5s")
        seekBack.clicked.connect(self._seekBackFilter)
        seekBackShortcut = QShortcut(QKeySequence(Qt.Key.Key_Left), self)
        seekBackShortcut.activated.connect(self._seekBackFilter)
        control_bar.addWidget(seekBack)

        seekForward = QPushButton("+5s")
        seekForward.clicked.connect(self._seekForwardFilter)
        seekForwardShortcut = QShortcut(QKeySequence(Qt.Key.Key_Right), self)
        seekForwardShortcut.activated.connect(self._seekForwardFilter)
        control_bar.addWidget(seekForward)

        self._filterVolumeSlider = QSlider(Qt.Orientation.Horizontal)
        self._filterVolumeSlider.setSliderPosition(50)
        self._filterVolumeSlider.sliderReleased.connect(
            lambda: self._audioOutput.setVolume(self._filterVolumeSlider.sliderPosition() / 100)
        )
        control_bar.addWidget(QLabel("Volume", margin=0))
        control_bar.addWidget(self._filterVolumeSlider)

        self._videoTimestamp = QLabel("00:00/00:00")
        self._videoTimestamp.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self._videoPlayer.positionChanged.connect(self._updateVideoTimestamp)
        control_bar.addWidget(self._videoTimestamp)

        control_bar.setAlignment(Qt.AlignmentFlag.AlignTop)
        video_layout.addLayout(control_bar)

        self.video = QWidget()  # video widget is saved st. it can be used in the other tab
        self.video.setLayout(video_layout)
        self.filterTab.addWidget(self.video, 1)

        # Status indicator
        self.filterActionDisplay = QLabel("Awaiting Instruction...")
        self.filterTab.addWidget(self.filterActionDisplay, alignment=Qt.AlignmentFlag.AlignBottom)

        # Action bar
        action_bar = QHBoxLayout()
        action_bar.setContentsMargins(0, 0, 0, 0)

        confirm = QPushButton("Confirm (No Shortcut)")
        confirm.clicked.connect(self._filterRunQueued)
        action_bar.addWidget(confirm)

        undo = QPushButton("Undo (S)")
        undo.clicked.connect(self._filterUndo)
        undoShortcut = QShortcut(QKeySequence(Qt.Key.Key_S), self)
        undoShortcut.activated.connect(self._filterUndo)
        action_bar.addWidget(undo)

        dele = QPushButton("Delete (D)")
        dele.clicked.connect(self._filterDelete)
        deleShortcut = QShortcut(QKeySequence(Qt.Key.Key_D), self)
        deleShortcut.activated.connect(self._filterDelete)
        action_bar.addWidget(dele)

        rev = QPushButton("Review (A)")
        rev.clicked.connect(self._filterReview)
        revShortcut = QShortcut(QKeySequence(Qt.Key.Key_A), self)
        revShortcut.activated.connect(self._filterReview)
        action_bar.addWidget(rev)

        nex = QPushButton("Next (W)")
        nex.clicked.connect(self._filterNext)
        nexShortcut = QShortcut(QKeySequence(Qt.Key.Key_W), self)
        nexShortcut.activated.connect(self._filterNext)
        action_bar.addWidget(nex)

        self.filterTab.addLayout(action_bar)

        video_picker.setLayout(self.filterTab)
        self.addTab(video_picker, "Filter Videos")

        # Comparison tab
        compareTab = QWidget()
        self._video1path = ""
        self._video2path = ""
        self._job = None
        self._tct = None
        self.compareTab = QVBoxLayout()

        compare_file_bar = QHBoxLayout()
        self._compareDisplay = QLabel("Choose videos, then select Blend to begin.")
        compare_file_bar.addWidget(self._compareDisplay, stretch=1)

        video1btn = QPushButton("Choose Video 1...")
        video1btn.clicked.connect(self._compareSetVideo1)
        compare_file_bar.addWidget(video1btn)

        video2btn = QPushButton("Choose Video 2...")
        video2btn.clicked.connect(self._compareSetVideo2)
        compare_file_bar.addWidget(video2btn)

        blendbtn = QPushButton("Blend!")
        blendbtn.clicked.connect(self._startCompare)
        compare_file_bar.addWidget(blendbtn)

        self.compareTab.addLayout(compare_file_bar)
        self.compareTab.addWidget(self.video, 1)

        compareTab.setLayout(self.compareTab)
        self.addTab(compareTab, "Blend2Compare")

        # On tab switch
        self.currentChanged.connect(self._moveVideoWidget)

        # const video widget locations
        self.video_pos = {
            0: (self.filterTab, 1),
            1: (self.compareTab, 1),
        }

        # Move to first window on start
        self._moveVideoWidget(0)

    def _moveVideoWidget(self, idx):

        self.deleteffmpegTempFolder()
        self._videoTimestamp.setText("00:00/00:00")
        layout, pos = self.video_pos[idx]
        layout.insertWidget(pos, self.video)
        self.filterActionDisplay.setText("Awaiting Instruction...")
        self.filterPathDisplay.setText("Select a folder to begin...")

    def _updateVideoTimestamp(self):
        secSinceStart = self._videoPlayer.position() // 1000
        duration = self._videoPlayer.duration() // 1000
        self._videoTimestamp.setText(
            f"{secSinceStart // 60:02d}:{secSinceStart % 60:02d}/{duration // 60:02d}:{duration % 60:02d}"
        )

    def _doublePlayBackFilterSpeed(self):
        self._videoPlayer.setPlaybackRate(self._videoPlayer.playbackRate() * 2)

    def _halfPlayBackFilterSpeed(self):
        self._videoPlayer.setPlaybackRate(self._videoPlayer.playbackRate() / 2)

    def _playPauseFilter(self):
        self._videoPlayer.pause() if self._videoPlayer.isPlaying() else self._videoPlayer.play()

    def _seekBackFilter(self):
        self._videoPlayer.setPosition(max(self._videoPlayer.position() - 5000, 0))

    def _seekForwardFilter(self):
        self._videoPlayer.setPosition(min(self._videoPlayer.position() + 5000, self._videoPlayer.duration() - 1))

    def _filterDelete(self) -> None:
        if self.currentIndex() != 0:
            return
        if self._filterVideoList:
            self._filterActionList.append(2)
            self.filterActionDisplay.setText(f"Queued deletion of {self._filterVideoList[self._filterVideoIndex]}")
            print(f"Queued deletion of {self._filterVideoList[self._filterVideoIndex]}")
            self._filterVideoIndex += 1
            self._filterUpdateVideoSource()
        else:
            self.filterActionDisplay.setText("Load a video first...")

    def _filterReview(self) -> None:
        if self.currentIndex() != 0:
            return
        if self._filterVideoList:
            self._filterActionList.append(1)
            self.filterActionDisplay.setText(f"Queued review of {self._filterVideoList[self._filterVideoIndex]}")
            print(f"Queued review of {self._filterVideoList[self._filterVideoIndex]}")
            self._filterVideoIndex += 1
            self._filterUpdateVideoSource()
        else:
            self.filterActionDisplay.setText("Load a video first...")

    def _filterNext(self) -> None:
        if self.currentIndex() != 0:
            return
        if self._filterVideoList:
            if self._filterVideoIndex >= len(self._filterVideoList):
                self.filterActionDisplay.setText("Reached End of List.")
                return
            self._filterActionList.append(0)
            self.filterActionDisplay.setText(f"Kept {self._filterVideoList[self._filterVideoIndex]}")
            print(f"Kept {self._filterVideoList[self._filterVideoIndex]}")
            self._filterVideoIndex += 1
            self._filterUpdateVideoSource()
        else:
            self.filterActionDisplay.setText("Load a video first...")

    def _filterUndo(self) -> None:
        if self.currentIndex() != 0:
            return
        if self._filterVideoIndex and self._filterVideoList:
            self._filterVideoIndex -= 1
            self.filterActionDisplay.setText(f"Undid action on {self._filterVideoList[self._filterVideoIndex]}")
            print(f"Undid action on {self._filterVideoList[self._filterVideoIndex]}")
            self._filterActionList.pop()
            self._filterUpdateVideoSource()
        elif self._filterVideoIndex or self._filterVideoList:
            self.filterActionDisplay.setText("Nothing to Undo.")
        else:
            self.filterActionDisplay.setText("Load a video first.")

    def _filterRunQueued(self) -> None:
        if self._filterInputPath and self._filterOutputPath:
            self._videoPlayer.pause()
            self._videoPlayer.setSource(QUrl())
            for file, action in zip(self._filterVideoList, self._filterActionList):
                if action == 2:
                    send2trash(file)
                    print(f"Deleted {file}")
                elif action == 1:
                    filename = os.path.basename(file.replace("\\", "/"))
                    name, ext = os.path.splitext(filename)

                    output = os.path.join(self._filterOutputPath, name + ext)

                    idx = 0
                    while os.path.exists(output):
                        idx += 1
                        output = os.path.join(self._filterOutputPath, f"{name} ({idx}){ext}")

                    os.rename(file, output)
                    print(f"Moved {output}")

            self.filterActionDisplay.setText(f"Processed {self._filterVideoIndex} files...")
            self._filterVideoIndex = 0
            self._filterActionList = []
            self._filterVideoList = []
            self._filterInputPath = ""
            self.filterPathDisplay.setText("Select another folder to continue...")
            self._filterUpdateVideoSource()

        elif not self._filterOutputPath:
            self.filterActionDisplay.setText("Specify the review folder to continue.")

    def _filterUpdateVideoSource(self) -> None:
        if len(self._filterVideoList) > 0 and self._filterVideoIndex < len(self._filterVideoList):
            self._videoPlayer.setSource(QUrl.fromLocalFile(self._filterVideoList[self._filterVideoIndex]))
            self._videoPlayer.play()
            self.filterPathDisplay.setText(self._filterVideoList[self._filterVideoIndex])
        elif self._filterInputPath != "" and not len(self._filterVideoList):
            self.filterPathDisplay.setText(f"No videos found in {self._filterInputPath}")
            self._filterInputPath = ""

    def _setFilterFolderPath(self) -> None:
        self._filterInputPath = QFileDialog.getExistingDirectory(
            self, "Choose Source Folder...", self._defaultExplorerDirectory
        )
        self._filterVideoIndex = 0
        self._filterActionList = []

        self._setFilterVideoList()
        self._filterUpdateVideoSource()
        self.filterActionDisplay.setText(f"Loaded {len(self._filterVideoList)} videos.")

    def _setFilterReviewPath(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Choose Review Folder...", self._defaultExplorerDirectory)
        self._defaultExplorerDirectory = path
        self._filterOutputPath = os.path.abspath(path)
        self.filterActionDisplay.setText(f"Review folder set to: {self._filterOutputPath}")
        print(f"Review folder set to: {self._filterOutputPath}")

    def _setFilterVideoList(self) -> None:
        self._filterVideoList = []
        if self._filterInputPath == "":
            self.filterPathDisplay.setText("Select a folder to begin...")
            return

        print(f"Video folder set to: {self._filterOutputPath}")
        self._defaultExplorerDirectory = self._filterInputPath
        for dirpath, _, filenames in os.walk(os.path.abspath(self._filterInputPath)):
            for file in filenames:
                if os.path.splitext(file)[1].lower() in VIDEO_EXTENSIONS:
                    self._filterVideoList.append(os.path.abspath(os.path.join(dirpath, file)))

    def _compareSetVideo1(self) -> None:
        self._video1path, _ = QFileDialog.getOpenFileName(self, "Choose Video...", self._defaultExplorerDirectory)
        if self._video1path:
            self._compareDisplay.setText(f"Video 1 set to {self._video1path}")
            print(f"Video 1 set to {self._video1path}")
            self._defaultExplorerDirectory = os.path.dirname(self._video1path)
        else:
            self._compareDisplay.setText("Invalid video 1")

    def _compareSetVideo2(self) -> None:
        self._video2path, _ = QFileDialog.getOpenFileName(self, "Choose Video...", self._defaultExplorerDirectory)
        if self._video2path:
            self._compareDisplay.setText(f"Video 2 set to {self._video2path}")
            print(f"Video 2 set to {self._video2path}")
            self._defaultExplorerDirectory = os.path.dirname(self._video2path)
        else:
            self._compareDisplay.setText("Invalid video 2")

    def _startCompare(self):
        if (not self._video1path) or (not self._video2path):
            self._compareDisplay.setText("Choose videos, then select Blend to begin.")
            return

        self._compareDisplay.setText("Blending! Wait for ffmpeg to calculate differences.")
        print(f"Comparing {self._video1path} and {self._video2path}")
        self._videoTimestamp.setText("00:00/00:00")
        self._videoPlayer.stop()
        self._videoPlayer.setSource(QUrl())
        if self._job:
            self._job.cleanup()
        job = TranscodeCompare(self._video1path, self._video2path)
        self._job = job
        tct = _TranscodeThread(job, self)
        tct.done.connect(self._transcodeDone)
        tct.failed.connect(self._transcodeFail)
        tct.cancelled.connect(lambda job: job.cleanup())
        tct.finished.connect(lambda thread=tct: self._transcodeThreadFinished(thread))
        self._tct = tct
        tct.start()

    def _transcodeDone(self, job, path):
        if job is not self._job:
            job.cleanup()
            return
        self._videoPlayer.setSource(QUrl.fromLocalFile(path))
        self._videoPlayer.play()
        print(f"Temp video file: {path}")
        self._compareDisplay.setText("Differences appear as highlights...")

    def _transcodeFail(self, job, err):
        job.cleanup()
        if job is self._job:
            print(f"Transcode failed: {err}")
            print("Common issues:\nffmpeg missing\nVideos not matching in size\nVideos not matching in length")
            self._compareDisplay.setText(f"Transcode failed: {err}")

    def _transcodeThreadFinished(self, thread):
        if self._tct is thread:
            self._tct = None
        thread.deleteLater()

    def deleteffmpegTempFolder(self):
        self._videoPlayer.pause()
        self._videoPlayer.setSource(QUrl())
        if self._job:
            self._job.cancel()
        if self._tct and self._tct.isRunning():
            self._tct.wait(3000)
        if self._job:
            self._job.cleanup()


class _TranscodeThread(QThread):
    done = Signal(object, str)
    failed = Signal(object, str)
    cancelled = Signal(object)

    def __init__(self, job, parent=None):
        super().__init__(parent)
        self._job = job

    def run(self):
        try:
            path = self._job.transcode()
        except TranscodeCancelled:
            self.cancelled.emit(self._job)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(self._job, str(exc))
        else:
            self.done.emit(self._job, path)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.setMinimumSize(600, 400)
    window.show()
    app.aboutToQuit.connect(window.deleteffmpegTempFolder)
    app.exec()
