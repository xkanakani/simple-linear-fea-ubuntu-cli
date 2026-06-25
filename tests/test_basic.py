import os
import tempfile
import unittest

import simple_linear_fea


class SolverSmokeTest(unittest.TestCase):
    def test_sample_model_runs(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            deck_path = os.path.join(tmpdir, "sample.deck")
            out_path = os.path.join(tmpdir, "sample.out.txt")
            with open(deck_path, "w", encoding="utf-8") as handle:
                handle.write(simple_linear_fea.sample_deck_text())

            result = simple_linear_fea.run(deck_path, out_path)

            self.assertEqual(len(result.model.nodes), 100)
            self.assertEqual(len(result.model.elements), 81)
            self.assertTrue(os.path.exists(out_path))
            self.assertGreater(max(abs(value) for value in result.displacements), 0.0)
            self.assertEqual(len(result.element_results), 81)


if __name__ == "__main__":
    unittest.main()
