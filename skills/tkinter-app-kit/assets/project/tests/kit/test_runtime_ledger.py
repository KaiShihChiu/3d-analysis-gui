"""WriteLedger: what Cancel says was written is what the disk holds (problem P-JOB-7)."""
import os
import shutil
import tempfile
import threading
import unittest

from tkkit.runtime.ledger import STAGING_MARK, WriteLedger


class LedgerCase(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="tkkit-ledger-test-")
        self.addCleanup(shutil.rmtree, self.folder, True)

    def path(self, name):
        return os.path.join(self.folder, name)

    def on_disk(self):
        return sorted(os.listdir(self.folder))


class WriteTests(LedgerCase):
    def test_a_write_puts_the_file_in_place_and_records_it(self):
        ledger = WriteLedger()
        self.assertTrue(ledger.write(self.path("a.txt"), b"one"))
        self.assertTrue(ledger.write(self.path("b.txt"), "two"))            # a str in a binary mode
        self.assertTrue(ledger.write(self.path("c.txt"), "three", mode="w"))
        self.assertEqual(ledger.written(), [self.path("a.txt"), self.path("b.txt"), self.path("c.txt")])
        self.assertEqual(self.on_disk(), ["a.txt", "b.txt", "c.txt"])
        with open(self.path("b.txt"), "rb") as fh:
            self.assertEqual(fh.read(), b"two")
        with open(self.path("c.txt"), "rb") as fh:
            self.assertEqual(fh.read(), b"three")

    def test_a_writer_function_writes_the_staging_file_itself(self):
        ledger = WriteLedger()
        seen = []

        def writer(staging):
            seen.append(staging)
            with open(staging, "wb") as fh:
                fh.write(b"made by the writer")
        self.assertTrue(ledger.write(self.path("w.bin"), writer=writer))
        self.assertIn(STAGING_MARK, os.path.basename(seen[0]))
        self.assertEqual(os.path.dirname(seen[0]), self.folder, "beside its target: the move is atomic")
        self.assertEqual(self.on_disk(), ["w.bin"])

    def test_a_write_after_close_returns_false_and_leaves_nothing(self):
        ledger = WriteLedger()
        ledger.write(self.path("a.txt"), b"one")
        self.assertEqual(ledger.close(), [self.path("a.txt")])
        self.assertTrue(ledger.closed)
        self.assertFalse(ledger.write(self.path("late.txt"), b"too late"))
        self.assertEqual(self.on_disk(), ["a.txt"])
        self.assertEqual(ledger.close(), [self.path("a.txt")], "closing twice gives the same list")

    def test_a_write_replaces_an_older_file_only_when_it_finishes(self):
        ledger = WriteLedger()
        with open(self.path("a.txt"), "wb") as fh:
            fh.write(b"old")
        ledger.close()
        self.assertFalse(ledger.write(self.path("a.txt"), b"new"))
        with open(self.path("a.txt"), "rb") as fh:
            self.assertEqual(fh.read(), b"old", "a discarded write leaves the file that was there")

    def test_a_failed_write_leaves_no_staging_file_and_is_raised(self):
        ledger = WriteLedger()

        def writer(staging):
            with open(staging, "wb") as fh:
                fh.write(b"half")
            raise ValueError("the disk said no")
        with self.assertRaises(ValueError):
            ledger.write(self.path("x.txt"), writer=writer)
        self.assertEqual(self.on_disk(), [])
        self.assertEqual(ledger.written(), [])

    def test_summary_counts_through_the_words_helper(self):
        ledger = WriteLedger()
        self.assertEqual(ledger.summary(), "No file was written.")
        ledger.write(self.path("a.txt"), b"1")
        self.assertEqual(ledger.summary(), "1 file was written.")
        ledger.write(self.path("b.txt"), b"2")
        self.assertEqual(ledger.summary(), "2 files were written.")
        self.assertEqual(ledger.summary("picture"), "2 pictures were written.")


class CancelTests(LedgerCase):
    def test_cancel_inside_a_file_the_disk_holds_what_close_returned(self):
        """The writer is inside its third file when Cancel closes the ledger: that file never
        appears, and the words of the page (the list `close` returned) match the disk."""
        ledger = WriteLedger()
        inside = threading.Event()
        go_on = threading.Event()
        results = []

        def slow_writer(staging):
            with open(staging, "wb") as fh:
                fh.write(b"part")
                inside.set()
                go_on.wait(10.0)
                fh.write(b" and the rest")

        def work():
            results.append(ledger.write(self.path("1.txt"), b"one"))
            results.append(ledger.write(self.path("2.txt"), b"two"))
            results.append(ledger.write(self.path("3.txt"), writer=slow_writer))
            results.append(ledger.write(self.path("4.txt"), b"four"))

        t = threading.Thread(target=work)
        t.start()
        self.assertTrue(inside.wait(10.0), "the writer reached the inside of its third file")
        said = ledger.close()                       # Cancel, at the click
        self.assertEqual(said, [self.path("1.txt"), self.path("2.txt")])
        go_on.set()
        t.join(10.0)
        self.assertFalse(t.is_alive())
        self.assertEqual(results, [True, True, False, False])
        self.assertEqual(self.on_disk(), ["1.txt", "2.txt"], "the disk holds exactly what close() returned")
        self.assertEqual(ledger.summary(), "2 files were written.")

    def test_many_threads_writing_while_close_happens(self):
        """Eight threads write as fast as they can; the ledger is closed in the middle. Whatever
        the timing, the disk and the ledger agree and no staging file is left."""
        for _round in range(5):
            folder = tempfile.mkdtemp(prefix="round-", dir=self.folder)
            ledger = WriteLedger()
            started = threading.Barrier(9)
            done = []

            def work(k, folder=folder, ledger=ledger, started=started, done=done):
                started.wait(10.0)
                n = 0
                for i in range(200):
                    if not ledger.write(os.path.join(folder, "%d-%03d.txt" % (k, i)), b"x" * 64):
                        break
                    n += 1
                done.append(n)

            threads = [threading.Thread(target=work, args=(k,)) for k in range(8)]
            for t in threads:
                t.start()
            started.wait(10.0)
            while len(ledger.written()) < 40 and any(t.is_alive() for t in threads):
                pass
            said = ledger.close()
            for t in threads:
                t.join(20.0)
            self.assertFalse(any(t.is_alive() for t in threads))
            on_disk = sorted(os.listdir(folder))
            self.assertEqual(on_disk, sorted(os.path.basename(p) for p in said))
            self.assertFalse([n for n in on_disk if STAGING_MARK in n], "no staging file is left")
            self.assertEqual(sum(done), len(said), "every write that returned True is in the list")
            self.assertEqual(ledger.written(), said, "nothing was added after the close")


if __name__ == "__main__":
    unittest.main()
