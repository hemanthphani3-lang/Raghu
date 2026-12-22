import 'package:flutter/material.dart';
import 'package:flutter_svg/flutter_svg.dart';

class PravahBrandLogo extends StatelessWidget {
  const PravahBrandLogo({
    super.key,
    this.size = 36,
    this.showWordmark = true,
    this.darkText = true,
  });

  final double size;
  final bool showWordmark;
  final bool darkText;

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        SvgPicture.asset(
          'assets/branding/pravah_logo_mark.svg',
          width: size,
          height: size,
          semanticsLabel: 'PRAVAH Logo',
        ),
        if (showWordmark) ...[
          const SizedBox(width: 10),
          Flexible(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  'PRAVAH',
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    fontSize: 16,
                    fontWeight: FontWeight.w800,
                    letterSpacing: 1.1,
                    color: darkText ? const Color(0xFF0F172A) : Colors.white,
                  ),
                ),
                Text(
                  'Visakhapatnam Citizen Safety',
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w500,
                    color: darkText ? const Color(0xFF475569) : const Color(0xFFCBD5E1),
                  ),
                ),
              ],
            ),
          ),
        ],
      ],
    );
  }
}
