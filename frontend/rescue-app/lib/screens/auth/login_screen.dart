import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../auth/auth_controller.dart';
import '../../core/branding/pravah_brand_logo.dart';
import '../../core/config/app_env.dart';
import '../../core/theme/pravah_theme.dart';
import '../../state/providers.dart';

class RescueLoginScreen extends ConsumerStatefulWidget {
  const RescueLoginScreen({super.key});

  @override
  ConsumerState<RescueLoginScreen> createState() => _RescueLoginScreenState();
}

class _RescueLoginScreenState extends ConsumerState<RescueLoginScreen> {
  final _formKey = GlobalKey<FormState>();
  final _emailCtrl = TextEditingController();
  final _passwordCtrl = TextEditingController();

  @override
  void dispose() {
    _emailCtrl.dispose();
    _passwordCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!(_formKey.currentState?.validate() ?? false)) return;
    await ref.read(rescueAuthProvider.notifier).signIn(
          _emailCtrl.text.trim(),
          _passwordCtrl.text,
        );
  }

  @override
  Widget build(BuildContext context) {
    final auth = ref.watch(rescueAuthProvider);
    final healthAsync = ref.watch(rescueBackendHealthProvider);
    final isBusy = auth.status == RescueAuthStatus.authenticating;

    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(20),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 440),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Expanded(child: PravahBrandLogo()),
                      const SizedBox(width: 8),
                      Chip(
                        label: Text(
                          healthAsync.hasValue ? 'API Online' : 'API Check',
                          style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700),
                        ),
                        backgroundColor: healthAsync.hasValue
                            ? RescueColors.operationalGreenSoft
                            : RescueColors.slate300,
                      ),
                    ],
                  ),
                  const SizedBox(height: 20),
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(20),
                      child: Form(
                        key: _formKey,
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            const Text(
                              'Rescue Personnel Sign In',
                              style: TextStyle(
                                fontSize: 20,
                                fontWeight: FontWeight.w800,
                                color: RescueColors.slate900,
                              ),
                            ),
                            const SizedBox(height: 6),
                            const Text(
                              'Universal Visakhapatnam field responder app shared across all five active departments. Your department & rescue team are bound automatically via GET /api/v1/auth/me.',
                              style: TextStyle(fontSize: 13, color: RescueColors.slate700),
                            ),
                            if (!AppEnv.isSupabaseConfigured) ...[
                              const SizedBox(height: 12),
                              Container(
                                padding: const EdgeInsets.all(12),
                                decoration: BoxDecoration(
                                  color: RescueColors.moderateAmberSoft,
                                  borderRadius: BorderRadius.circular(10),
                                ),
                                child: const Text(
                                  'Supabase Dart defines missing. Pass --dart-define-from-file=.env for live sign-in.',
                                  style: TextStyle(fontSize: 12),
                                ),
                              ),
                            ],
                            if (auth.errorMessage != null) ...[
                              const SizedBox(height: 12),
                              Container(
                                padding: const EdgeInsets.all(12),
                                decoration: BoxDecoration(
                                  color: RescueColors.emergencyRedSoft,
                                  borderRadius: BorderRadius.circular(10),
                                  border: Border.all(color: RescueColors.emergencyRed),
                                ),
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      auth.errorMessage!,
                                      style: const TextStyle(
                                        fontSize: 12,
                                        color: RescueColors.emergencyRed,
                                        fontWeight: FontWeight.w700,
                                      ),
                                    ),
                                    if (auth.status == RescueAuthStatus.unauthorizedRole)
                                      TextButton(
                                        onPressed: () => ref.read(rescueAuthProvider.notifier).logout(),
                                        child: const Text('Clear Unauthorized Session'),
                                      ),
                                  ],
                                ),
                              ),
                            ],
                            const SizedBox(height: 14),
                            TextFormField(
                              controller: _emailCtrl,
                              keyboardType: TextInputType.emailAddress,
                              decoration: const InputDecoration(labelText: 'Responder Email'),
                              validator: (v) =>
                                  (v == null || !v.contains('@')) ? 'Enter a valid email' : null,
                            ),
                            const SizedBox(height: 14),
                            TextFormField(
                              controller: _passwordCtrl,
                              obscureText: true,
                              decoration: const InputDecoration(labelText: 'Password'),
                              validator: (v) =>
                                  (v == null || v.length < 6) ? 'Minimum 6 characters' : null,
                            ),
                            const SizedBox(height: 18),
                            FilledButton(
                              onPressed: isBusy ? null : _submit,
                              child: Text(isBusy ? 'Verifying Personnel Profile...' : 'Sign In'),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
