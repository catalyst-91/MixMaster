"""Thread-safe queue shared by the main station and its control surface."""
from threading import RLock


class LiveQueue:
    def __init__(self):
        self.guard = RLock()
        self.ids = []
        self.revision = 0
        self.autofill = True
        self.locked = None
        self.limit = 200

    def snapshot(self):
        with self.guard:
            return self.revision, tuple(self.ids), self.autofill, self.locked

    def update(self, expected, action, track=None, index=None, enabled=None):
        with self.guard:
            if expected != self.revision:
                raise ValueError('The queue changed. Review the latest order and try again.')
            order = self.ids.copy()
            locked = self.locked
            autofill = self.autofill
            if action in ('append', 'next'):
                if track is None:
                    raise ValueError('Choose a track.')
                if track in order:
                    order.remove(track)
                order.insert(0 if action == 'next' else len(order), track)
            elif action in ('move', 'remove'):
                if track not in order:
                    raise ValueError('The track has already left the queue.')
                order.remove(track)
                if action == 'move':
                    if index is None or not 0 <= index <= len(order):
                        raise ValueError('Invalid queue position.')
                    order.insert(index, track)
            elif action == 'lock':
                if track is None or (order and track != order[0]):
                    raise ValueError('Choose the next track before locking the transition.')
                if track not in order:
                    order.insert(0, track)
                locked = track
            elif action == 'unlock':
                locked = None
            elif action == 'autofill':
                if enabled is None:
                    raise ValueError('Choose whether Auto DJ should refill the queue.')
                autofill = enabled
            else:
                raise ValueError('Unknown queue action.')
            if locked is not None and (not order or order[0] != locked):
                raise ValueError('Unlock the next transition before changing it.')
            if len(order) > self.limit:
                raise ValueError('The live queue is full.')
            self.ids, self.autofill, self.locked = order, autofill, locked
            self.revision += 1

    def selection(self):
        with self.guard:
            return (self.ids[0], True) if self.ids else (None, self.autofill)

    def commit_selection(self, track, selection, *, drop_unavailable=False):
        with self.guard:
            if self.selection() != selection:
                return False
            return self.commit(track, self.revision, drop_unavailable=drop_unavailable)

    def commit(self, track, expected, *, drop_unavailable=False):
        """Consume the incoming track only as it enters the mix."""
        with self.guard:
            if expected != self.revision:
                return False
            if track in self.ids:
                self.ids.remove(track)
                if self.locked == track:
                    self.locked = None
                self.revision += 1
            elif drop_unavailable:
                return False
            return True
