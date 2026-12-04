import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import 'open_url.dart';
import 'providers.dart';
import 'screens/report_screen.dart';
import 'screens/run_screen.dart';
import 'screens/settings_sheet.dart';
import 'screens/tasks_screen.dart';
import 'theme.dart';
import 'widgets/glass.dart';
import 'widgets/starfield_background.dart';

void main() {
  runApp(const ProviderScope(child: AgentTrapApp()));
}

GoRouter _buildRouter() => GoRouter(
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
    transitionDuration: disableAnim ? Duration.zero : const Duration(milliseconds: 220),
    transitionsBuilder: (_, animation, secondaryAnimation, child) {
      final curved = CurvedAnimation(parent: animation, curve: Curves.easeOutCubic);
      return FadeTransition(
        opacity: curved,
        child: ScaleTransition(
          scale: Tween<double>(begin: 0.985, end: 1.0).animate(curved),
          child: child,
        ),
      );
    },
  );
}

class AgentTrapApp extends ConsumerStatefulWidget {
  const AgentTrapApp({super.key});

  @override
  ConsumerState<AgentTrapApp> createState() => _AgentTrapAppState();
}

class _AgentTrapAppState extends ConsumerState<AgentTrapApp> {
  late final GoRouter _router = _buildRouter();

  @override
  void dispose() {
    _router.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final isDark = ref.watch(settingsProvider.select((s) => s.isDarkTheme));
    return MaterialApp.router(
      title: 'AgentTrap',
      theme: isDark ? AgentTrapTheme.auroraNight() : AgentTrapTheme.frost(),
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
    final isDark = ref.watch(settingsProvider.select((s) => s.isDarkTheme));
    final bannerMsgs = <String>[];
    if (!st.isStaticDemo) {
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
            final modeText = st.isStaticDemo
                ? 'STATIC DEMO'
                : (st.offlineMode ? 'OFFLINE' : (st.health?.mode == 'LIVE' ? 'LIVE' : 'OFFLINE'));
            final content = Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 720),
                child: Column(
                  children: [
                    if (st.isStaticDemo)
                      Padding(
                        padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
                        child: TranslucentTile(
                          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                          radius: 16,
                          child: Row(
                            children: [
                              Icon(
                                Icons.info_outline,
                                size: 18,
                                color: Theme.of(context).colorScheme.secondary,
                              ),
                              const SizedBox(width: 10),
                              const Expanded(
                                child: Text(
                                  'Static demo: replayed results from a real run. Run locally for live generation',
                                  style: TextStyle(fontSize: 12.5, height: 1.3),
                                ),
                              ),
                              const SizedBox(width: 8),
                              TextButton(
                                onPressed: () => openExternalUrl(
                                  'https://github.com/Manideep71234/agenttrap#readme',
                                ),
                                child: const Text('README'),
                              ),
                            ],
                          ),
                        ),
                      ),
                    if (bannerMsgs.isNotEmpty)
                      MaterialBanner(
                        content: Text(
                          bannerMsgs.join(' | '),
                          maxLines: 3,
                          overflow: TextOverflow.ellipsis,
                        ),
                        backgroundColor: Theme.of(context).colorScheme.error.withValues(alpha: 0.14),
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

            return StarfieldBackground(
              isDark: isDark,
              pointerNotifier: appPointerNotifier,
              child: Scaffold(
                backgroundColor: Colors.transparent,
                body: NestedScrollView(
                  headerSliverBuilder: (_, _) => [
                    SliverAppBar(
                      backgroundColor: Colors.transparent,
                      surfaceTintColor: Colors.transparent,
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
                            backgroundColor: isDark
                                ? const Color(0xFF0B1F17).withValues(alpha: 0.94)
                                : const Color(0xFFF6FBF8).withValues(alpha: 0.96),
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
                            backgroundColor: Colors.transparent,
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
                          VerticalDivider(
                            width: 1,
                            color: isDark
                                ? Colors.white.withValues(alpha: 0.10)
                                : Colors.black.withValues(alpha: 0.08),
                          ),
                          Expanded(child: content),
                        ],
                      )
                    : content,
              ),
              bottomNavigationBar: isWide
                  ? null
                  : NavigationBar(
                      backgroundColor: isDark
                          ? const Color(0xFF07110D).withValues(alpha: 0.72)
                          : Colors.white.withValues(alpha: 0.78),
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
              ),
            );
          },
        ),
      ),
    );
  }
}
