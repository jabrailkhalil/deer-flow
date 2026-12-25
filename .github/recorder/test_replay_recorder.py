import base64
import hashlib
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from replay_recorder import record_figure

# Static 1 x 1 RGB PNG with a single teal pixel.
PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNgaK8HAAGRAQexvnUwAAAAAElFTkSuQmCC"


class RecorderTests(unittest.TestCase):
    def setUp(self):
        self.emit, self.close, self.fig = Mock(), Mock(), Mock()
        self.fig.savefig.side_effect = lambda file, format: file.write(base64.b64decode(PNG))
        stubs = {"IPython.display": SimpleNamespace(display=self.emit),
                 "matplotlib.pyplot": SimpleNamespace(close=self.close)}
        mock_host = patch.dict(sys.modules, stubs)
        mock_host.start()
        self.addCleanup(mock_host.stop)

    def record(self, **overrides):
        fields = dict(data={"y": [2], "x": [1]}, axes={"label": "cm"}, metric="r",
                      rule="Negative correlation", op="<", value=-0.1, threshold=0)
        return record_figure(self.fig, **{**fields, **overrides})

    def test_exact_display(self):
        self.assertIsNone(self.record())
        self.close.assert_called_once_with(self.fig)
        self.fig.savefig.assert_called_once()
        self.assertEqual(self.fig.savefig.call_args.kwargs, {"format": "png"})
        expected = dict(png="5f057ae269102edfade3c36ae78a1c5d3790ac5188b2f27e35edd2be3a6b133c",
                        data=hashlib.sha256(b'{"x":[1],"y":[2]}').hexdigest(),
                        axes=hashlib.sha256(b'{"label":"cm"}').hexdigest(), metric="r",
                        rule="Negative correlation", op="<", value=-0.1, threshold=0)
        self.emit.assert_called_once_with({"image/png": PNG}, raw=True, metadata={"replay_v1": expected})

    def test_invalid_records_are_never_emitted(self):
        for bad in [{"threshold": True}, {"value": float("inf")}, {"threshold": 2**53},
                    {"data": [[float("nan")]]}, {"axes": {}}, {"axes": {2: "cm"}},
                    {"data": {"x": {1}}}, {"op": "="}, {"metric": ""}, {"metric": "x\u202e"},
                    {"rule": " y"}, {"rule": "x\ny"}, {"rule": "😀" * 81}]:
            with self.subTest(bad=bad), self.assertRaises((ValueError, TypeError)):
                self.record(**bad)
        self.emit.assert_not_called()
        self.fig.savefig.assert_not_called()

    def test_render_failure_still_closes(self):
        self.fig.savefig.side_effect = RuntimeError("Unavailable backend")
        with self.assertRaises(RuntimeError):
            self.record()
        self.close.assert_called_once_with(self.fig)
        self.emit.assert_not_called()

    def test_invalid_image_is_rejected(self):
        self.fig.savefig.side_effect = lambda file, format: file.write(b"bad")
        with self.assertRaises(ValueError):
            self.record()
        self.emit.assert_not_called()


if __name__ == "__main__":
    unittest.main()
