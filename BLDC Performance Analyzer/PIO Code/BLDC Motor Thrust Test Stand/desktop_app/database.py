import os
import sqlite3
import time

class DatabaseManager:
    def __init__(self, db_path="thrust_stand_data.db"):
        if not os.path.isabs(db_path):
            app_dir = os.path.dirname(os.path.abspath(__file__))
            db_path = os.path.join(app_dir, db_path)
        self.db_path = db_path
        self.init_db()
        
    def init_db(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Create runs table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS runs (
                run_id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                battery_type TEXT,
                propeller_type TEXT,
                motor_type TEXT,
                esc_type TEXT,
                motor_kv TEXT,
                motor_weight TEXT,
                notes TEXT
            )
        """)
        
        # Ensure newer columns are present for older DBs
        for col in ["motor_type", "esc_type", "motor_kv", "motor_weight", "notes"]:
            try:
                cursor.execute(f"ALTER TABLE runs ADD COLUMN {col} TEXT")
            except sqlite3.OperationalError:
                pass
        
        # Create telemetry_data table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS telemetry_data (
                data_id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id INTEGER,
                elapsed_seconds REAL,
                throttle INTEGER,
                voltage REAL,
                current REAL,
                power REAL,
                thrust REAL,
                efficiency REAL,
                FOREIGN KEY (run_id) REFERENCES runs (run_id) ON DELETE CASCADE
            )
        """)
        
        # Create catalog tables
        cursor.execute("CREATE TABLE IF NOT EXISTS battery_catalog (name TEXT PRIMARY KEY)")
        cursor.execute("CREATE TABLE IF NOT EXISTS propeller_catalog (name TEXT PRIMARY KEY)")
        cursor.execute("CREATE TABLE IF NOT EXISTS motor_catalog (name TEXT PRIMARY KEY)")
        cursor.execute("CREATE TABLE IF NOT EXISTS esc_catalog (name TEXT PRIMARY KEY)")
        
        # Create motor_specs table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS motor_specs (
                motor_model TEXT PRIMARY KEY,
                configuration TEXT,
                stator_dia TEXT,
                stator_len TEXT,
                shaft_dia TEXT,
                dimensions TEXT,
                idle_current TEXT,
                max_current TEXT,
                max_power TEXT,
                resistance TEXT,
                standard_props TEXT,
                max_thrust_props TEXT,
                photo_path TEXT
            )
        """)
        
        # Prepopulate catalogs with defaults if empty
        cursor.execute("SELECT COUNT(*) FROM battery_catalog")
        if cursor.fetchone()[0] == 0:
            cursor.executemany("INSERT OR IGNORE INTO battery_catalog (name) VALUES (?)", [
                ("3S 1300mAh LiPo",), ("4S 1500mAh LiPo",), ("6S 1300mAh LiPo",), ("6S 4500mAh LiPo",)
            ])
            
        cursor.execute("SELECT COUNT(*) FROM propeller_catalog")
        if cursor.fetchone()[0] == 0:
            cursor.executemany("INSERT OR IGNORE INTO propeller_catalog (name) VALUES (?)", [
                ("HQProp 5043 3-Blade",), ("Gemfan 51466 3-Blade",), ("APC 1045 2-Blade",), ("APC 1245 2-Blade",)
            ])
            
        cursor.execute("SELECT COUNT(*) FROM motor_catalog")
        if cursor.fetchone()[0] == 0:
            cursor.executemany("INSERT OR IGNORE INTO motor_catalog (name) VALUES (?)", [
                ("A2212",), ("XING2 2207",), ("BrotherHobby 2806.5",), ("Emax ECO II 2207",), ("T-Motor F60 PRO IV",)
            ])
            
        cursor.execute("SELECT COUNT(*) FROM esc_catalog")
        if cursor.fetchone()[0] == 0:
            cursor.executemany("INSERT OR IGNORE INTO esc_catalog (name) VALUES (?)", [
                ("SpeedyBee 50A 4-in-1",), ("Hobbywing XRotor 60A",), ("APEX 40A Single ESC",), ("KISS 25A 4-in-1",)
            ])
            
        conn.commit()
        conn.close()
        
    def create_run(self, battery_type, propeller_type, motor_type="", esc_type="", motor_kv="", motor_weight="", notes=""):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute("""
            INSERT INTO runs (timestamp, battery_type, propeller_type, motor_type, esc_type, motor_kv, motor_weight, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (timestamp, battery_type, propeller_type, motor_type, esc_type, motor_kv, motor_weight, notes))
        run_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return run_id
        
    def add_telemetry(self, run_id, points):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.executemany("""
            INSERT INTO telemetry_data (run_id, elapsed_seconds, throttle, voltage, current, power, thrust, efficiency)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, [(run_id, p[0], p[1], p[2], p[3], p[4], p[5], p[6]) for p in points])
        conn.commit()
        conn.close()
        
    def get_all_runs(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT r.run_id, r.timestamp, r.battery_type, r.propeller_type, r.motor_type, r.esc_type, r.motor_kv, r.motor_weight, r.notes, COUNT(t.data_id)
            FROM runs r
            LEFT JOIN telemetry_data t ON r.run_id = t.run_id
            GROUP BY r.run_id
            ORDER BY r.run_id DESC
        """)
        rows = cursor.fetchall()
        conn.close()
        return rows
        
    def get_run_telemetry(self, run_id):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT elapsed_seconds, throttle, voltage, current, power, thrust, efficiency
            FROM telemetry_data
            WHERE run_id = ?
            ORDER BY data_id ASC
        """, (run_id,))
        rows = cursor.fetchall()
        conn.close()
        return rows
        
    def get_run_peak_telemetry(self, run_id):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT elapsed_seconds, throttle, voltage, current, power, thrust, efficiency
            FROM telemetry_data
            WHERE run_id = ?
            ORDER BY throttle DESC, data_id ASC
            LIMIT 1
        """, (run_id,))
        row = cursor.fetchone()
        conn.close()
        return row
        
    def get_run_avg_voltage(self, run_id):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT AVG(voltage) FROM telemetry_data WHERE run_id = ?
        """, (run_id,))
        row = cursor.fetchone()
        conn.close()
        return row[0] if row and row[0] is not None else 0.0
        
    def get_catalog_items(self, table_name):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(f"SELECT name FROM {table_name} ORDER BY name ASC")
        rows = [r[0] for r in cursor.fetchall()]
        conn.close()
        return rows

    def add_catalog_item(self, table_name, name):
        if not name.strip():
            return False
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        try:
            cursor.execute(f"INSERT OR IGNORE INTO {table_name} (name) VALUES (?)", (name.strip(),))
            conn.commit()
            success = cursor.rowcount > 0
        except Exception:
            success = False
        conn.close()
        return success

    def remove_catalog_item(self, table_name, name):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(f"DELETE FROM {table_name} WHERE name = ?", (name,))
        conn.commit()
        conn.close()
        
    def delete_run(self, run_id):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM runs WHERE run_id = ?", (run_id,))
        cursor.execute("DELETE FROM telemetry_data WHERE run_id = ?", (run_id,))
        conn.commit()
        conn.close()

    def get_motor_specs(self, motor_model):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT configuration, stator_dia, stator_len, shaft_dia, dimensions, 
                   idle_current, max_current, max_power, resistance, standard_props, max_thrust_props, photo_path
            FROM motor_specs
            WHERE motor_model = ?
        """, (motor_model,))
        row = cursor.fetchone()
        conn.close()
        if row:
            return {
                "configuration": row[0],
                "stator_dia": row[1],
                "stator_len": row[2],
                "shaft_dia": row[3],
                "dimensions": row[4],
                "idle_current": row[5],
                "max_current": row[6],
                "max_power": row[7],
                "resistance": row[8],
                "standard_props": row[9],
                "max_thrust_props": row[10],
                "photo_path": row[11]
            }
        return None

    def save_motor_specs(self, motor_model, specs):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO motor_specs (
                motor_model, configuration, stator_dia, stator_len, shaft_dia, dimensions,
                idle_current, max_current, max_power, resistance, standard_props, max_thrust_props, photo_path
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            motor_model, specs.get("configuration", ""), specs.get("stator_dia", ""), specs.get("stator_len", ""),
            specs.get("shaft_dia", ""), specs.get("dimensions", ""), specs.get("idle_current", ""),
            specs.get("max_current", ""), specs.get("max_power", ""), specs.get("resistance", ""),
            specs.get("standard_props", ""), specs.get("max_thrust_props", ""), specs.get("photo_path", "")
        ))
        conn.commit()
        conn.close()

    def get_point_near_throttle(self, run_id, throttle_pulse):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT voltage, current, power, thrust, efficiency, throttle
            FROM telemetry_data
            WHERE run_id = ?
            ORDER BY ABS(throttle - ?) ASC
            LIMIT 1
        """, (run_id, throttle_pulse))
        row = cursor.fetchone()
        conn.close()
        return row
        
    def get_runs_by_motor(self, motor_model):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT run_id, propeller_type, esc_type, battery_type
            FROM runs
            WHERE motor_type = ?
            ORDER BY run_id ASC
        """, (motor_model,))
        rows = cursor.fetchall()
        conn.close()
        return rows

    def get_all_motor_models(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT DISTINCT motor_type 
            FROM runs 
            WHERE motor_type IS NOT NULL AND TRIM(motor_type) != '' 
            ORDER BY motor_type ASC
        """)
        rows = [r[0] for r in cursor.fetchall()]
        conn.close()
        return rows

    def get_run_datasheet_points(self, run_id):
        """
        Retrieves all distinct recorded steady-state telemetry points across the throttle sweep range for a test run.
        Groups by exact commanded/recorded throttle percentage (e.g. 0%, 5%, 10%, 15%, ... or fine intervals)
        to preserve the maximum step resolution recorded during the test.
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT voltage, current, power, thrust, efficiency, throttle
            FROM telemetry_data
            WHERE run_id = ?
            ORDER BY data_id ASC
        """, (run_id,))
        rows = cursor.fetchall()
        conn.close()
        
        if not rows:
            return []
            
        from collections import defaultdict
        buckets = defaultdict(list)
        
        for v, c, p, t, eff, thr in rows:
            # Calculate exact throttle percentage (e.g. 1050 us -> 5%, 1025 us -> 2.5%)
            pct = round((thr - 1000.0) / 10.0, 1)
            pct = max(0.0, min(100.0, pct))
            # Format: integer if whole number (e.g. 5, 10, 15), float if decimal (e.g. 2.5)
            pct_key = int(pct) if pct.is_integer() else pct
            buckets[pct_key].append((v, c, p, t, eff, thr))
            
        points = []
        for step_pct in sorted(buckets.keys()):
            pts = buckets[step_pct]
            if not pts:
                continue
            avg_v = sum(p[0] for p in pts) / len(pts)
            avg_c = sum(p[1] for p in pts) / len(pts)
            avg_p = sum(p[2] for p in pts) / len(pts)
            avg_t = sum(p[3] for p in pts) / len(pts)
            avg_eff = (avg_t / avg_p) if avg_p > 0.1 else 0.0
            points.append((f"{step_pct}%", avg_v, avg_c, avg_p, avg_t, avg_eff))
            
        return points

