import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.db import connect

c = connect()
cur = c.cursor()
cur.execute(
    """
    SELECT record_id, record_date, complexion_hex, face_color,
           tongue_body_color, tongue_coat_color
    FROM health_records WHERE user_id=%s
    ORDER BY record_id DESC LIMIT 12
    """,
    ("user_902020",),
)
print("records:")
for r in cur.fetchall():
    print(dict(r))
cur.execute(
    """
    SELECT sample_id, record_id, device_key, modality, captured_at, cct_raw, cct_used, L
    FROM color_calib_samples
    WHERE record_id >= 399
    ORDER BY sample_id DESC LIMIT 30
    """
)
print("samples:")
for r in cur.fetchall():
    print(dict(r))
c.close()
