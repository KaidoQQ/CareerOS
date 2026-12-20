import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from benchmarks import review_replay
from job_studio import core, filter_review, prescore


class ReviewReplayTests(unittest.TestCase):
    def test_only_new_definite_votes_in_profile(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(core, "DATA", Path(folder)):
            filter_review.save_profile(1, {"name": "Second"}, create=True)
            with core.connect() as db:
                db.executemany("""INSERT INTO review_cards(owner,batch,job_id,job,score,deferred,reason,choice)
                    VALUES(?,?,?,?,0,0,'',?)""", [
                    (owner, batch, str(i), json.dumps({"title": "Private " + str(i)}), vote)
                    for i, (owner, batch, vote) in enumerate([
                        (1, 1, "want"), (1, 2, "unsure"), (2, 2, "skip"), (1, 2, "skip")])])
            with patch.object(prescore, "scoring_inputs", return_value=({}, [])), \
                    patch.object(prescore, "score_batch", return_value=[
                        {"verdict": "keep", "signals": {"requirements": {"unknown": False}}}]) as score:
                result = review_replay.replay(1, after_batch=1)
                self.assertEqual(score.call_args.args[0], [{"title": "Private 3"}])
                self.assertEqual(result["current"]["unwanted_drafted"], 1)
                self.assertNotIn("Private", json.dumps(result))
                with self.assertRaisesRegex(ValueError, "No labelled cards"):
                    review_replay.replay(1, after_batch=2)
