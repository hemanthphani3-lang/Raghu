import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'core/theme/pravah_theme.dart';
import 'navigation/app_router.dart';
import 'services/rescue_services.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await SupabaseBootstrap.initializeIfConfigured();
  runApp(const ProviderScope(child: PravahRescueApp()));
}

class PravahRescueApp extends ConsumerWidget {
  const PravahRescueApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final router = ref.watch(rescueRouterProvider);

    return MaterialApp.router(
      title: 'PRAVAH Rescue',
      debugShowCheckedModeBanner: false,
      theme: buildPravahRescueTheme(),
      routerConfig: router,
      localizationsDelegates: const [
        GlobalMaterialLocalizations.delegate,
        GlobalWidgetsLocalizations.delegate,
        GlobalCupertinoLocalizations.delegate,
      ],
      supportedLocales: const [Locale('en')],
    );
  }
}
