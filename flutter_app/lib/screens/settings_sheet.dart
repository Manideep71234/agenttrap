import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../providers.dart';

class SettingsSheet extends ConsumerStatefulWidget {
  const SettingsSheet({super.key});

  @override
  ConsumerState<SettingsSheet> createState() => _SettingsSheetState();
}

class _SettingsSheetState extends ConsumerState<SettingsSheet> {
  late final TextEditingController _urlCtrl;
  late final TextEditingController _tokenCtrl;
  String? _testResult;
  bool _testing = false;

  @override
  void initState() {
    super.initState();
    final s = ref.read(settingsProvider);
    _urlCtrl = TextEditingController(text: s.baseUrl);
    _tokenCtrl = TextEditingController(text: s.token);
  }

  @override
  void dispose() {
    _urlCtrl.dispose();
    _tokenCtrl.dispose();
    super.dispose();
  }

  Future<void> _saveAndTest() async {
    setState(() {
      _testing = true;
      _testResult = null;
    });
    ref.read(settingsProvider.notifier).update(_urlCtrl.text, _tokenCtrl.text);
    try {
      final h = await ref.read(apiClientProvider).getHealth();
      await ref.read(factoryProvider.notifier).refreshAll();
      if (mounted) {
        setState(() => _testResult = 'Connected! Mode: ${h.mode}, Docker: ${h.dockerAvailable}');
      }
    } catch (e) {
      if (mounted) setState(() => _testResult = 'Connection failed: $e');
    } finally {
      if (mounted) setState(() => _testing = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final isDark = ref.watch(settingsProvider.select((s) => s.isDarkTheme));
    return SingleChildScrollView(
      padding: EdgeInsets.fromLTRB(
        16,
        16,
        16,
        16 + MediaQuery.of(context).viewInsets.bottom,
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Settings', style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 8),
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            title: const Text('Aurora Night (Dark Glass)'),
            subtitle: Text(
              isDark ? 'Deep aurora gradient with frosted glass' : 'Frost light glass theme active',
            ),
            value: isDark,
            onChanged: (v) => ref.read(settingsProvider.notifier).setDarkTheme(v),
          ),
          const SizedBox(height: 8),
          TextField(
            controller: _urlCtrl,
            decoration: const InputDecoration(
              labelText: 'Backend URL (e.g. http://127.0.0.1:8000)',
            ),
          ),
          const SizedBox(height: 10),
          TextField(
            controller: _tokenCtrl,
            obscureText: true,
            decoration: const InputDecoration(
              labelText: 'Bearer Token (for --allow-lan)',
            ),
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              FilledButton.icon(
                onPressed: _testing ? null : _saveAndTest,
                icon: const Icon(Icons.network_check),
                label: Text(_testing ? 'Testing...' : 'Save & Test Connection'),
              ),
            ],
          ),
          if (_testResult != null) ...[
            const SizedBox(height: 10),
            Text(_testResult!, style: const TextStyle(fontWeight: FontWeight.w600)),
          ],
        ],
      ),
    );
  }
}
