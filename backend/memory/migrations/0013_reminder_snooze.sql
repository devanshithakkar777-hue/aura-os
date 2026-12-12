-- Gentle reminders: snooze reminders for a task (focus kit).
CREATE TABLE IF NOT EXISTS reminder_snooze (
    task_id TEXT PRIMARY KEY,
    until TEXT NOT NULL                 -- ISO time, no reminder for this task before it
);
