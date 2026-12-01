"""Crack scores, read from and written to the database.

    reads   qc_data.vw_sem_crack_score
    writes  qc_data.usp_sem_crack_score_set

WHY THEY ARE KEPT. Scoring a capture takes about five seconds, so a sample
opened twice is ten seconds spent arriving at the same number. Read back, the
second look is instant, and the scores become something that can be counted:
how often the model and the operators agree, and on which electrodes they do
not.

ONLY THE CURRENT MODEL'S. A score carries the model that made it, and a score
from a model that is no longer installed is not an answer about this model. It
is left where it is, for the record, and the capture is scored again.

FEATURE BY PRESENCE, like everything else in this schema. A database without
migration 022 has neither object: the read answers nothing, the write says it
could not, and the panel scores every time as it did before the table existed.

Pure in the sense that matters: it is handed a session, holds no connection,
and knows nothing about Qt.
"""

from __future__ import annotations

SCHEMA = "qc_data"


def load_scores(session, generation: str, electrode: str,
                position: str) -> dict[str, dict]:
    """``{filename: {score, note, model_id}}`` for one sample's captures."""
    try:
        rows = session.rows(
            f"SELECT [filename], [score], [note], [model_id] "
            f"FROM [{SCHEMA}].[vw_sem_crack_score] "
            f"WHERE [generation] = ? AND [electrode] = ? AND [position] = ?",
            (str(generation), str(electrode), str(position)))
    except Exception as e:
        print(f"Could not read the crack scores of {electrode}: {e}")
        return {}

    scores: dict[str, dict] = {}
    for row in rows:
        name = str(row.get("filename") or "").strip()
        try:
            value = float(row.get("score"))
        except (TypeError, ValueError):
            continue
        if name:
            scores[name] = {"score": value,
                            "note": str(row.get("note") or ""),
                            "model_id": str(row.get("model_id") or "")}
    return scores


def save_score(session, generation: str, electrode: str, position: str,
               filename: str, score: float, model_id: str,
               note: str = "") -> bool:
    """Record one capture's score. False where it could not be written.

    False rather than an exception: this is a panel stamped DEMO writing down
    what it worked out, and a database that cannot take it is a reason to go
    on showing the number, not to lose the window.
    """
    if not str(model_id or "").strip():
        print("Refusing to store a crack score with no model behind it.")
        return False
    try:
        session.call(f"[{SCHEMA}].[usp_sem_crack_score_set]",
                     generation=str(generation), electrode=str(electrode),
                     position=str(position), filename=str(filename),
                     score=round(float(score), 3), model_id=str(model_id),
                     note=str(note or "")[:200])
        return True
    except Exception as e:
        print(f"Could not store the crack score of {filename}: {e}")
        return False
