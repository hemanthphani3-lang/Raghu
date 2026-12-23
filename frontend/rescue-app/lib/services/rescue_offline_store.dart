import 'dart:convert';

import 'package:path/path.dart' as p;
import 'package:sqflite/sqflite.dart';

import '../models/rescue_models.dart';

/// SQLite persistence for authorized rescue mission cache & offline field action queue.
class RescueOfflineStore {
  Database? _db;

  Future<Database> _database() async {
    if (_db != null && _db!.isOpen) return _db!;
    final dbDir = await getDatabasesPath();
    final dbPath = p.join(dbDir, 'pravah_rescue_offline.db');
    _db = await openDatabase(
      dbPath,
      version: 1,
      onCreate: (db, version) async {
        await db.execute('''
          CREATE TABLE cached_missions (
            mission_id TEXT PRIMARY KEY,
            payload_json TEXT NOT NULL,
            cached_at TEXT NOT NULL
          )
        ''');
        await db.execute('''
          CREATE TABLE pending_actions (
            local_id INTEGER PRIMARY KEY AUTOINCREMENT,
            action_type TEXT NOT NULL,
            mission_id TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            sync_status TEXT NOT NULL,
            last_error TEXT
          )
        ''');
      },
    );
    return _db!;
  }

  Future<void> cacheMissionsJson(List<Map<String, dynamic>> rawList) async {
    final db = await _database();
    final batch = db.batch();
    final now = DateTime.now().toUtc().toIso8601String();
    batch.delete('cached_missions');
    for (final raw in rawList) {
      final mid = raw['id']?.toString() ?? '';
      if (mid.isNotEmpty) {
        batch.insert(
          'cached_missions',
          {
            'mission_id': mid,
            'payload_json': jsonEncode(raw),
            'cached_at': now,
          },
          conflictAlgorithm: ConflictAlgorithm.replace,
        );
      }
    }
    await batch.commit(noResult: true);
  }

  Future<void> cacheMissionList(List<RescueMissionRecord> missions) async {
    final db = await _database();
    final batch = db.batch();
    final now = DateTime.now().toUtc().toIso8601String();
    batch.delete('cached_missions');
    for (final m in missions) {
      batch.insert(
        'cached_missions',
        {
          'mission_id': m.id,
          'payload_json': jsonEncode({
            'id': m.id,
            'mission_code': m.missionCode,
            'incident_id': m.incidentId,
            'incident_code': m.incidentCode,
            'incident_title': m.incidentTitle,
            'incident_summary': m.incidentSummary,
            'hazard_type': m.hazardType,
            'severity_level': m.severityLevel,
            'urgency_score': m.urgencyScore,
            'department_id': m.departmentId,
            'department_code': m.departmentCode,
            'department_name': m.departmentName,
            'rescue_team_id': m.rescueTeamId,
            'rescue_team_code': m.rescueTeamCode,
            'rescue_team_name': m.rescueTeamName,
            'resource_id': m.resourceId,
            'resource_code': m.resourceCode,
            'resource_name': m.resourceName,
            'mission_status': m.missionStatus,
            'priority_level': m.priorityLevel,
            'target_location': {
              'latitude': m.targetLocation.latitude,
              'longitude': m.targetLocation.longitude,
            },
            'instructions': m.instructions,
            'estimated_distance_m': m.estimatedDistanceM,
            'estimated_duration_s': m.estimatedDurationS,
            'route_source': m.routeSource,
            'completion_verified_at': m.completionVerifiedAt,
          }),
          'cached_at': now,
        },
        conflictAlgorithm: ConflictAlgorithm.replace,
      );
    }
    await batch.commit(noResult: true);
  }

  Future<List<RescueMissionRecord>> loadCachedMissions() async {
    try {
      final db = await _database();
      final rows = await db.query('cached_missions', orderBy: 'cached_at DESC');
      return rows
          .map((r) => RescueMissionRecord.fromJson(
              jsonDecode(r['payload_json'] as String) as Map<String, dynamic>))
          .toList(growable: false);
    } catch (_) {
      return const [];
    }
  }

  Future<void> enqueueAction({
    required String actionType,
    required String missionId,
    required Map<String, dynamic> payload,
  }) async {
    final db = await _database();
    await db.insert('pending_actions', {
      'action_type': actionType,
      'mission_id': missionId,
      'payload_json': jsonEncode(payload),
      'created_at': DateTime.now().toUtc().toIso8601String(),
      'sync_status': 'pending',
    });
  }

  Future<List<PendingOfflineMissionAction>> loadPendingActions() async {
    try {
      final db = await _database();
      final rows = await db.query('pending_actions', orderBy: 'local_id ASC');
      return rows.map(PendingOfflineMissionAction.fromDbMap).toList(growable: false);
    } catch (_) {
      return const [];
    }
  }

  Future<void> markActionFailed(int localId, String err) async {
    final db = await _database();
    await db.update(
      'pending_actions',
      {'sync_status': 'failed', 'last_error': err},
      where: 'local_id = ?',
      whereArgs: [localId],
    );
  }

  Future<void> removeAction(int localId) async {
    final db = await _database();
    await db.delete('pending_actions', where: 'local_id = ?', whereArgs: [localId]);
  }
}
