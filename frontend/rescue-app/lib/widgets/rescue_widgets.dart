import 'package:flutter/material.dart';

import '../core/theme/pravah_theme.dart';

class RescuePhaseTwoNotice extends StatelessWidget {
  const RescuePhaseTwoNotice({
    super.key,
    required this.title,
    required this.summary,
    this.preparedItems = const [],
  });

  final String title;
  final String summary;
  final List<String> preparedItems;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: RescueColors.moderateAmberSoft,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: RescueColors.moderateAmber, width: 1.5),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.schedule, color: RescueColors.moderateAmber),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  title,
                  style: const TextStyle(
                    fontWeight: FontWeight.w800,
                    fontSize: 15,
                    color: RescueColors.slate900,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            summary,
            style: const TextStyle(fontSize: 13, color: RescueColors.slate700),
          ),
          if (preparedItems.isNotEmpty) ...[
            const SizedBox(height: 10),
            for (final item in preparedItems)
              Padding(
                padding: const EdgeInsets.only(bottom: 4),
                child: Row(
                  children: [
                    const Icon(Icons.check_circle_outline, size: 16, color: RescueColors.operationalBlue),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(item, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                    ),
                  ],
                ),
              ),
          ],
        ],
      ),
    );
  }
}

Color availabilityColorForStatus(String status) {
  switch (status.toLowerCase()) {
    case 'standby':
    case 'available':
      return RescueColors.operationalGreen;
    case 'mobilizing':
    case 'returning':
      return RescueColors.moderateAmber;
    case 'deployed':
      return RescueColors.highOrange;
    default:
      return RescueColors.slate500;
  }
}
