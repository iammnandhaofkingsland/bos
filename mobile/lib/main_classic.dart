// The first BOS phone app: every screen drawn in Flutter. Still builds with
//   flutter run -t lib/main_classic.dart
// The default app (lib/main.dart) now shows the BOS web app inside a native shell, so the phone gets
// every new screen (UPI payments included) the moment the server is updated.
import 'package:flutter/material.dart';

import 'core/api.dart';
import 'core/l10n.dart';
import 'core/motion.dart';
import 'core/session.dart';
import 'core/theme.dart';
import 'features/onboarding.dart';
import 'features/shell.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await L10n.load();
  final session = Session(Api());
  runApp(BosApp(session: session));
  await session.start();
}

class BosApp extends StatelessWidget {
  const BosApp({super.key, required this.session});
  final Session session;

  @override
  Widget build(BuildContext context) {
    return SessionScope(
      session: session,
      child: MaterialApp(
        title: 'BOS',
        debugShowCheckedModeBanner: false,
        theme: buildTheme(),
        home: const _Gate(),
      ),
    );
  }
}

/// Picks the screen: splash while starting, onboarding until there is a business, then the app.
/// Each change of screen cross-fades, so the app never blinks.
class _Gate extends StatelessWidget {
  const _Gate();
  @override
  Widget build(BuildContext context) {
    final s = SessionScope.of(context);
    final Widget page;
    if (!s.ready) {
      page = const _Splash(key: ValueKey('splash'));
    } else if (!s.signedIn) {
      page = const Onboarding(key: ValueKey('signin'));
    } else if (s.businesses.isEmpty) {
      page = const Onboarding(key: ValueKey('setup'), startAtSetup: true);
    } else {
      page = const Shell(key: ValueKey('shell'));
    }
    return AnimatedSwitcher(duration: Motion.off(context) ? Duration.zero : Motion.slow, child: page);
  }
}

/// The brand mark springs in on Parsley Green while the session starts.
class _Splash extends StatelessWidget {
  const _Splash({super.key});
  @override
  Widget build(BuildContext context) => Scaffold(
        backgroundColor: C.parsley,
        body: Center(
          child: TweenAnimationBuilder<double>(
            tween: Tween(begin: Motion.off(context) ? 1 : 0, end: 1),
            duration: const Duration(milliseconds: 700),
            curve: Motion.spring,
            builder: (_, v, child) => Opacity(opacity: v.clamp(0.0, 1.0), child: Transform.scale(scale: .6 + .4 * v, child: child)),
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              Container(
                width: 96,
                height: 96,
                alignment: Alignment.center,
                decoration: BoxDecoration(color: C.lime, borderRadius: BorderRadius.circular(28), boxShadow: const [BoxShadow(color: C.kiwi, offset: Offset(0, 6))]),
                child: Text('B', style: money(44, color: C.parsley)),
              ),
              const SizedBox(height: 16),
              Text('BOS', style: money(30, color: C.mint)),
            ]),
          ),
        ),
      );
}
