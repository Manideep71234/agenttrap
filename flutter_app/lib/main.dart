import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import 'providers.dart';
import 'screens/report_screen.dart';
import 'screens/run_screen.dart';
import 'screens/settings_sheet.dart';
import 'screens/tasks_screen.dart';
import 'theme.dart';

void main() {
  runApp(const ProviderScope(child: AgentTrapApp()));
}

final _router = GoRouter(
  initialLocation: '/run',
  routes: [
    ShellRoute(
      builder: (context, state, child) => _AppShell(
        location: state.uri.path,
        child: child,
      ),
      routes: [
        GoRoute(path: '/run', builder: (_, _) => const RunScreen()),
        GoRoute(path: '/tasks', builder: (_, _) => const TasksScreen()),
        GoRoute(path: '/report', builder: (_, _) => const ReportScreen()),
      ],
    ),
  ],
);

class AgentTrapApp extends StatelessWidget {
  const AgentTrapApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp.router(
      title: 'AgentTrap',
      theme: AgentTrapTheme.light(),
      routerConfig: _router,
      debugShowCheckedModeBanner: false,
    );
  }
}

class _AppShell extends ConsumerWidget {
  const _AppShell({required this.location, required this.child});

  final String location;
  final Widget child;

  int get _selectedIndex {
    if (location.startsWith('/tasks')) return 1;
    if (location.startsWith('/report')) return 2;
    return 0;
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final st = ref.watch(factoryProvider);
    final bannerMsgs = <String>[];
    if (st.backendError != null) {
      bannerMsgs.add(st.backendError!);
    } else if (st.health != null) {
      if (!st.health!.dockerAvailable) {
        bannerMsgs.add('Docker unavailable: ${st.health!.dockerError ?? "start Docker Desktop"}');
      }
      if (!st.health!.modelValidationOk) {
        bannerMsgs.add(
          'Model validation failed: ${st.health!.modelValidationError ?? "check .env"}',
        );
      }
    }

    return PopScope(
      canPop: _selectedIndex == 0,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop && _selectedIndex != 0) {
          context.go('/run');
        }
      },
      child: Scaffold(
        body: NestedScrollView(
          headerSliverBuilder: (_, _) => [
            SliverAppBar(
              title: const Text('AgentTrap Factory'),
              floating: true,
              actions: [
                IconButton(
                  tooltip: 'Settings',
                  icon: const Icon(Icons.settings_outlined),
                  onPressed: () {
                    showModalBottomSheet<void>(
                      context: context,
                      isScrollControlled: true,
                      builder: (_) => const SettingsSheet(),
                    );
                  },
                ),
              ],
            ),
          ],
          body: Column(
            children: [
              if (bannerMsgs.isNotEmpty)
                MaterialBanner(
                  content: Text(bannerMsgs.join(' | ')),
                  backgroundColor: Colors.red.shade50,
                  actions: [
                    TextButton(
                      onPressed: () => ref.read(factoryProvider.notifier).refreshAll(),
                      child: const Text('Retry'),
                    ),
                  ],
                ),
              Expanded(child: child),
            ],
          ),
        ),
        bottomNavigationBar: NavigationBar(
          selectedIndex: _selectedIndex,
          onDestinationSelected: (idx) {
            if (idx == 0) context.go('/run');
            if (idx == 1) context.go('/tasks');
            if (idx == 2) context.go('/report');
          },
          destinations: const [
            NavigationDestination(icon: Icon(Icons.play_circle_outline), label: 'Run'),
            NavigationDestination(icon: Icon(Icons.list_alt), label: 'Tasks'),
            NavigationDestination(icon: Icon(Icons.assessment_outlined), label: 'Report'),
          ],
        ),
      ),
    );
  }
}
