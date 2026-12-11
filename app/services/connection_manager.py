from fastapi import WebSocket


class ConnectionManager:
    """Connexions WebSocket du chat.

    - `active` : les organisateurs, par projet — ils reçoivent tous les messages du projet.
    - `task_active` : les bénévoles, par TÂCHE — un bénévole ne reçoit que les
      messages des tâches auxquelles il est affecté (vérifié à la connexion).
    """

    def __init__(self):
        self.active: dict[int, list[WebSocket]] = {}
        self.task_active: dict[int, list[WebSocket]] = {}

    async def connect(self, project_id: int, websocket: WebSocket):
        await websocket.accept()
        self.active.setdefault(project_id, []).append(websocket)

    def disconnect(self, project_id: int, websocket: WebSocket):
        if project_id in self.active and websocket in self.active[project_id]:
            self.active[project_id].remove(websocket)

    async def connect_task(self, task_id: int, websocket: WebSocket):
        await websocket.accept()
        self.task_active.setdefault(task_id, []).append(websocket)

    def disconnect_task(self, task_id: int, websocket: WebSocket):
        if task_id in self.task_active and websocket in self.task_active[task_id]:
            self.task_active[task_id].remove(websocket)

    async def broadcast(self, project_id: int, message: dict, task_id: int | None = None):
        """Organisateurs du projet + (si le message concerne une tâche) les
        bénévoles connectés à cette tâche."""
        for ws in list(self.active.get(project_id, [])):
            try:
                await ws.send_json(message)
            except Exception:
                self.disconnect(project_id, ws)
        if task_id is not None:
            for ws in list(self.task_active.get(task_id, [])):
                try:
                    await ws.send_json(message)
                except Exception:
                    self.disconnect_task(task_id, ws)


manager = ConnectionManager()
