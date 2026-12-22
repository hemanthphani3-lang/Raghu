import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/branding/pravah_brand_logo.dart';
import '../../core/config/app_env.dart';
import '../../core/theme/pravah_theme.dart';
import '../../state/providers.dart';

class CivilianLoginScreen extends ConsumerStatefulWidget {
  const CivilianLoginScreen({super.key});

  @override
  ConsumerState<CivilianLoginScreen> createState() => _CivilianLoginScreenState();
}

class _CivilianLoginScreenState extends ConsumerState<CivilianLoginScreen> {
  final _formKey = GlobalKey<FormState>();
  final _emailCtrl = TextEditingController();
  final _passwordCtrl = TextEditingController();
  final _nameCtrl = TextEditingController();
  bool _isSignUp = false;

  @override
  void dispose() {
    _emailCtrl.dispose();
    _passwordCtrl.dispose();
    _nameCtrl.dispose();
    super.dispose();
  }

  Future<void> _submitAuth() async {
    if (!(_formKey.currentState?.validate() ?? false)) return;
    final notifier = ref.read(civilianAuthProvider.notifier);
    if (_isSignUp) {
      await notifier.signUp(
        _emailCtrl.text.trim(),
        _passwordCtrl.text,
        _nameCtrl.text.trim(),
      );
    } else {
      await notifier.signIn(_emailCtrl.text.trim(), _passwordCtrl.text);
    }
  }

  @override
  Widget build(BuildContext context) {
    final auth = ref.watch(civilianAuthProvider);
    final healthAsync = ref.watch(backendHealthProvider);
    final isBusy = auth.mode.name == 'authenticating';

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
                          style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600),
                        ),
                        backgroundColor: healthAsync.hasValue
                            ? PravahColors.operationalGreenSoft
                            : PravahColors.slate200,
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
                            Text(
                              _isSignUp ? 'Create Citizen Account' : 'Citizen Sign In',
                              style: const TextStyle(
                                fontSize: 20,
                                fontWeight: FontWeight.w700,
                                color: PravahColors.slate900,
                              ),
                            ),
                            const SizedBox(height: 6),
                            const Text(
                              'Access PRAVAH Visakhapatnam reporting foundations cleanly with your account or restricted guest access.',
                              style: TextStyle(fontSize: 13, color: PravahColors.slate700),
                            ),
                            if (!AppEnv.isSupabaseConfigured) ...[
                              const SizedBox(height: 12),
                              Container(
                                padding: const EdgeInsets.all(12),
                                decoration: BoxDecoration(
                                  color: PravahColors.moderateAmberSoft,
                                  borderRadius: BorderRadius.circular(10),
                                ),
                                child: const Text(
                                  'Supabase Dart defines are not passed. Email login requires SUPABASE_URL & SUPABASE_PUBLISHABLE_KEY; Guest Reporting remains testable with backend.',
                                  style: TextStyle(fontSize: 12),
                                ),
                              ),
                            ],
                            if (auth.errorMessage != null) ...[
                              const SizedBox(height: 12),
                              Container(
                                padding: const EdgeInsets.all(12),
                                decoration: BoxDecoration(
                                  color: PravahColors.emergencyRedSoft,
                                  borderRadius: BorderRadius.circular(10),
                                ),
                                child: Text(
                                  auth.errorMessage!,
                                  style: const TextStyle(
                                    fontSize: 12,
                                    color: PravahColors.emergencyRed,
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                              ),
                            ],
                            if (_isSignUp) ...[
                              const SizedBox(height: 14),
                              TextFormField(
                                controller: _nameCtrl,
                                decoration: const InputDecoration(labelText: 'Full Name'),
                                validator: (v) =>
                                    _isSignUp && (v == null || v.trim().length < 2)
                                        ? 'Enter your name'
                                        : null,
                              ),
                            ],
                            const SizedBox(height: 14),
                            TextFormField(
                              controller: _emailCtrl,
                              keyboardType: TextInputType.emailAddress,
                              decoration: const InputDecoration(labelText: 'Email Address'),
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
                              onPressed: isBusy ? null : _submitAuth,
                              child: Text(isBusy
                                  ? 'Signing In...'
                                  : (_isSignUp ? 'Create Account' : 'Sign In')),
                            ),
                            TextButton(
                              onPressed: () => setState(() => _isSignUp = !_isSignUp),
                              child: Text(_isSignUp
                                  ? 'Already registered? Sign In'
                                  : 'New to PRAVAH? Register Civilian Account'),
                            ),
                            const Divider(height: 24),
                            OutlinedButton.icon(
                              onPressed: isBusy
                                  ? null
                                  : () => ref
                                      .read(civilianAuthProvider.notifier)
                                      .enterGuestSession(),
                              icon: const Icon(Icons.shield_outlined),
                              label: const Text('Continue with Restricted Guest Access'),
                            ),
                            const SizedBox(height: 6),
                            const Text(
                              'Guest sessions call POST /api/v1/auth/guest-session (scope: report:submit_restricted only). No protected departmental records are accessible.',
                              textAlign: TextAlign.center,
                              style: TextStyle(fontSize: 11, color: PravahColors.slate500),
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
