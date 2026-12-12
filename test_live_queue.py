import unittest

from live_queue import LiveQueue


class LiveQueueTest(unittest.TestCase):
    def setUp(self):
        self.queue = LiveQueue()

    def change(self, action, track=None, **options):
        self.queue.update(self.queue.snapshot()[0], action, track, **options)

    def test_reorder_and_play_next(self):
        for track in ('a', 'b', 'c'):
            self.change('append', track)
        self.change('next', 'c')
        self.change('move', 'b', index=1)
        self.assertEqual(self.queue.snapshot()[1], ('c', 'b', 'a'))
        self.change('remove', 'b')
        self.assertEqual(self.queue.snapshot()[1], ('c', 'a'))

    def test_stale_write_cannot_override_live_selection(self):
        self.change('append', 'a')
        revision = self.queue.snapshot()[0]
        selected = self.queue.selection()
        self.change('next', 'b')
        with self.assertRaises(ValueError):
            self.queue.update(revision, 'remove', 'a')
        self.assertFalse(self.queue.commit_selection('a', selected))
        self.assertEqual(self.queue.snapshot()[1], ('b', 'a'))

    def test_lock_allows_edits_behind_current_transition(self):
        self.change('lock', 'a')
        selected = self.queue.selection()
        self.change('append', 'b')
        self.change('autofill', enabled=False)
        with self.assertRaises(ValueError):
            self.change('next', 'b')
        with self.assertRaises(ValueError):
            self.change('remove', 'a')
        self.assertTrue(self.queue.commit_selection('a', selected))
        _, pending, autofill, locked = self.queue.snapshot()
        self.assertEqual(pending, ('b',))
        self.assertFalse(autofill)
        self.assertIsNone(locked)

    def test_empty_queue_uses_autofill_setting(self):
        self.assertEqual(self.queue.selection(), (None, True))
        self.change('autofill', enabled=False)
        self.assertEqual(self.queue.selection(), (None, False))
