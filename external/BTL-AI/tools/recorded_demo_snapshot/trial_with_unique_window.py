import os
from evaluation.pad_runner import TrialDisplay
from evaluation.cli import main
original = TrialDisplay.__init__
def init(self):
    original(self)
    self.cv2.setWindowTitle(self.title, os.environ['PAD_RECORD_TITLE'])
TrialDisplay.__init__ = init
raise SystemExit(main())
