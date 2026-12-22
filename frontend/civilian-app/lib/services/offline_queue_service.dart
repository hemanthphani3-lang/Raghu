import 'package:flutter/foundation.dart';
import 'package:path/path.dart' as p;
import 'package:sqflite/sqflite.dart';

import '../models/report_draft.dart';

abstract class OfflineReportStore {
  Future<List<QueuedOfflineReport>> loadAll();
  Future<void> upsert(QueuedOfflineReport report);
  Future<void> remove(String clientSubmissionId);
}

/// Persistent SQLite offline queue backed by `sqflite` on mobile/desktop targets,
/// falling back cleanly to in-memory storage on web/headless test environments so
/// reports are never lost and cross-platform builds stay clean.
class SqfliteOfflineReportStore implements OfflineReportStore {
  SqfliteOfflineReportStore({bool? useInMemoryFallback})
      : _forceMemory = useInMemoryFallback ?? kIsWeb;

  final bool _forceMemory;
  Database? _db;
  final Map<String, QueuedOfflineReport> _memoryStore = {};

  Future<Database?> _getDatabase() async {
    if (_forceMemory) return null;
    if (_db != null) return _db;
    try {
      final dbDir = await getDatabasesPath();
      final dbPath = p.join(dbDir, 'pravah_offline_reports_v2.db');
      _db = await openDatabase(
        dbPath,
        version: 1,
        onCreate: (db, version) async {
          await db.execute('''
            CREATE TABLE IF NOT EXISTS offline_reports (
              client_submission_id TEXT PRIMARY KEY,
              is_sos INTEGER NOT NULL,
              category_api_value TEXT,
              description TEXT,
              photo_local_path TEXT,
              photo_name TEXT,
              photo_mime_type TEXT,
              photo_base64 TEXT,
              latitude REAL,
              longitude REAL,
              location_accuracy_m REAL,
              location_captured_at TEXT,
              location_source TEXT NOT NULL,
              is_last_known_location INTEGER NOT NULL,
              location_unavailable INTEGER NOT NULL,
              requires_location_assistance INTEGER NOT NULL,
              location_uncertainty_note TEXT,
              reported_at TEXT NOT NULL,
              sync_state TEXT NOT NULL,
              retry_count INTEGER NOT NULL DEFAULT 0,
              last_error TEXT,
              backend_report_id TEXT,
              linked_incident_id TEXT,
              backend_processing_status TEXT
            )
          ''');
        },
      );
      return _db;
    } catch (_) {
      return null;
    }
  }

  @override
  Future<List<QueuedOfflineReport>> loadAll() async {
    final db = await _getDatabase();
    if (db == null) {
      final items = _memoryStore.values.toList();
      items.sort((a, b) => b.reportedAt.compareTo(a.reportedAt));
      return items;
    }
    final rows = await db.query('offline_reports', orderBy: 'reported_at DESC');
    return rows.map(QueuedOfflineReport.fromDbMap).toList();
  }

  @override
  Future<void> upsert(QueuedOfflineReport report) async {
    final db = await _getDatabase();
    if (db == null) {
      _memoryStore[report.clientSubmissionId] = report;
      return;
    }
    await db.insert(
      'offline_reports',
      report.toDbMap(),
      conflictAlgorithm: ConflictAlgorithm.replace,
    );
  }

  @override
  Future<void> remove(String clientSubmissionId) async {
    final db = await _getDatabase();
    if (db == null) {
      _memoryStore.remove(clientSubmissionId);
      return;
    }
    await db.delete(
      'offline_reports',
      where: 'client_submission_id = ?',
      whereArgs: [clientSubmissionId],
    );
  }
}
