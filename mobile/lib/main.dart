import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'shell/web_shell.dart';

/// BOS on the phone: the BOS web app in a native shell. The shell adds what a browser cannot do on a phone:
/// the phone's own speech recogniser and voice in eight languages, and (on Android) reading UPI credit SMS
/// and merchant-app payment alerts so customers' QR payments reach the books without the owner saying them.
Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  SystemChrome.setSystemUIOverlayStyle(const SystemUiOverlayStyle(
    statusBarColor: Color(0xFF0B0B0E),
    statusBarIconBrightness: Brightness.light,
    systemNavigationBarColor: Color(0xFF0B0B0E),
    systemNavigationBarIconBrightness: Brightness.light,
  ));
  runApp(const BosShellApp());
}

class BosShellApp extends StatelessWidget {
  const BosShellApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'BOS',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(brightness: Brightness.dark, scaffoldBackgroundColor: const Color(0xFF0B0B0E),
          colorScheme: const ColorScheme.dark(primary: Color(0xFFC5F36B), surface: Color(0xFF16161B))),
      home: const WebShell(),
    );
  }
}
