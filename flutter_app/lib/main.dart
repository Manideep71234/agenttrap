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
        GoRoute(
          path: '/run',
          pageBuilder: (c, s) => _fadePage(c, s, const RunScreen()),
        ),
        GoRoute(
          path: '/tasks',
          pageBuilder: (c, s) => _fadePage(c, s, const TasksScreen()),
        ),
        GoRoute(
          path: '/report',
          pageBuilder: (c, s) => _fadePage(c, s, const ReportScreen()),
        ),
      ],
    ),
  ],
);

CustomTransitionPage<void> _fadePage(
  BuildContext context,
  GoRouterState state,
  Widget child,
) {
  final disableAnim = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
  return CustomTransitionPage<void>(
    key: state.pageKey,
    child: child,
    transitionDuration: disableAnim ? Duration.zero : const Duration(milliseconds: 200),
    transitionsBuilder: (_, animation, _, child) =>
        FadeTransition(opacity: animation, child: child),
  );
}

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

  void _navigate(BuildContext context, int idx) {
    if (idx == 0) context.go('/run');
    if (idx == 1) context.go('/tasks');
    if (idx == 2) context.go('/report');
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
      child: SafeArea(
        child: LayoutBuilder(
          builder: (context, constraints) {
            final isWide = constraints.maxWidth >= 720;
            final modeText = st.offlineMode ? 'OFFLINE' : (st.health?.mode == 'LIVE' ? 'LIVE' : 'OFFLINE');
            final content = Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 720),
                child: Column(
                  children: [
                    if (bannerMsgs.isNotEmpty)
                      MaterialBanner(
                        content: Text(
                          bannerMsgs.join(' | '),
                          maxLines: 3,
                          overflow: TextOverflow.ellipsis,
                        ),
                        backgroundColor: AgentTrapTheme.error.withValues(alpha: 0.1),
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
            );

            return Scaffold(
              body: NestedScrollView(
                headerSliverBuilder: (_, _) => [
                  SliverAppBar(
                    title: const Hero(
                      tag: 'brand-title',
                      child: Material(
                        color: Colors.transparent,
                        child: Text(
                          'AgentTrap Factory',
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(fontSize: 20, fontWeight: FontWeight.bold),
                        ),
                      ),
                    ),
                    floating: true,
                    actions: [
                      Padding(
                        padding: const EdgeInsets.only(right: 4),
                        child: Chip(
                          visualDensity: VisualDensity.compact,
                          label: Text(modeText),
                        ),
                      ),
                      IconButton(
                        tooltip: 'Settings',
                        constraints: const BoxConstraints(minWidth: 48, minHeight: 48),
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
                body: isWide
                    ? Row(
                        children: [
                          NavigationRail(
                            selectedIndex: _selectedIndex,
                            onDestinationSelected: (i) => _navigate(context, i),
                            labelType: NavigationRailLabelType.all,
                            destinations: const [
                              NavigationRailDestination(
                                icon: Icon(Icons.play_circle_outline),
                                label: Text('Run'),
                              ),
                              NavigationRailDestination(
                                icon: Icon(Icons.list_alt),
                                label: Text('Tasks'),
                              ),
                              NavigationRailDestination(
                                icon: Icon(Icons.assessment_outlined),
                                label: Text('Report'),
                              ),
                            ],
                          ),
                          const VerticalDivider(width: 1),
                          Expanded(child: content),
                        ],
                      )
                    : content,
              ),
              bottomNavigationBar: isWide
                  ? null
                  : NavigationBar(
                      selectedIndex: _selectedIndex,
                      onDestinationSelected: (i) => _navigate(context, i),
                      destinations: const [
                        NavigationDestination(
                          icon: Icon(Icons.play_circle_outline),
                          label: 'Run',
                        ),
                        NavigationDestination(icon: Icon(Icons.list_alt), label: 'Tasks'),
                        NavigationDestination(
                          icon: Icon(Icons.assessment_outlined),
                          label: 'Report',
                        ),
                      ],
                    ),
            );
          },
        ),
      ),
    );
  }
}
