from collections import defaultdict


class Hub:
    def __init__(self):
        self._officer_sockets = defaultdict(set)

    def register_officer(self, loan_id, ws):
        self._officer_sockets[loan_id].add(ws)

    def unregister_officer(self, loan_id, ws):
        self._officer_sockets[loan_id].discard(ws)

    async def broadcast(self, loan_id, message):
        dead = []
        for ws in list(self._officer_sockets[loan_id]):
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._officer_sockets[loan_id].discard(ws)


hub = Hub()
