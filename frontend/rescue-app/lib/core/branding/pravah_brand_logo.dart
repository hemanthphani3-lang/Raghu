import 'package:flutter/material.dart';
import 'package:flutter_svg/flutter_svg.dart';

class PravahBrandLogo extends StatelessWidget {
  const PravahBrandLogo({
    super.key,
    this.size = 34,
    this.darkText = true,
  });

  final double size;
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
        const SizedBox(width: 10),
        Flexible(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                'PRAVAH RESCUE',
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  fontSize: 15,
                  fontWeight: FontWeight.w800,
                  letterSpacing: 1.0,
                  color: darkText ? const Color(0xFF0F172A) : Colors.white,
                ),
              ),
              Text(
                'Universal Field Responder App',
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.w600,
                  color: darkText ? const Color(0xFF475569) : const Color(0xFFCBD5E1),
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }
}
