import 'package:flutter/material.dart';

import '../core/theme/pravah_theme.dart';

class PhaseReservedNotice extends StatelessWidget {
  const PhaseReservedNotice({
    super.key,
    required this.title,
    required this.description,
    this.plannedIntegration,
  });

  final String title;
  final String description;
  final String? plannedIntegration;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: PravahColors.moderateAmberSoft,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: PravahColors.moderateAmber.withValues(alpha: 0.4)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Icon(Icons.schedule, color: PravahColors.moderateAmber, size: 22),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  title,
                  style: const TextStyle(
                    fontWeight: FontWeight.w700,
                    fontSize: 14,
                    color: PravahColors.slate900,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  description,
                  style: const TextStyle(fontSize: 13, color: PravahColors.slate700),
                ),
                if (plannedIntegration != null) ...[
                  const SizedBox(height: 8),
                  Chip(
                    label: Text(
                      plannedIntegration!,
                      style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600),
                    ),
                    backgroundColor: Colors.white,
                    side: const BorderSide(color: PravahColors.slate200),
                    visualDensity: VisualDensity.compact,
                  ),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class OneTapSosCard extends StatelessWidget {
  const OneTapSosCard({super.key, required this.onTap});

  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      button: true,
      label: 'One-Tap SOS Emergency Dispatch',
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(18),
        child: Container(
          width: double.infinity,
          padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 22),
          decoration: BoxDecoration(
            color: PravahColors.emergencyRed,
            borderRadius: BorderRadius.circular(18),
          ),
          child: const Row(
            children: [
              CircleAvatar(
                radius: 26,
                backgroundColor: Colors.white,
                child: Icon(Icons.sos_rounded, color: PravahColors.emergencyRed, size: 30),
              ),
              SizedBox(width: 16),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'ONE-TAP SOS',
                      style: TextStyle(
                        color: Colors.white,
                        fontSize: 18,
                        fontWeight: FontWeight.w800,
                        letterSpacing: 0.8,
                      ),
                    ),
                    SizedBox(height: 4),
                    Text(
                      'Immediate GPS emergency broadcast to all five Visakhapatnam departments.',
                      style: TextStyle(color: Color(0xFFFEE2E2), fontSize: 13),
                    ),
                  ],
                ),
              ),
              Icon(Icons.chevron_right_rounded, color: Colors.white, size: 28),
            ],
          ),
        ),
      ),
    );
  }
}
