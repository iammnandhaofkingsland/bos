import 'dart:async';

import 'package:flutter/material.dart';

import '../core/l10n.dart';
import '../core/motion.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../widgets/common.dart';

Future<void> _sheet(BuildContext context, Widget Function(BuildContext) builder) => showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      backgroundColor: C.paper,
      builder: (c) => SafeArea(child: Padding(padding: const EdgeInsets.fromLTRB(18, 0, 18, 18), child: builder(c))),
    );

Future<void> showLanguageSheet(BuildContext context) {
  final s = SessionScope.read(context);
  return _sheet(
    context,
    (c) => Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text(s.t('language'), style: txt(20, weight: FontWeight.w700)),
      const SizedBox(height: 10),
      for (final l in kLanguages)
        ListTile(
          title: Text(l.native, style: txt(19, weight: FontWeight.w600)),
          trailing: s.lang == l.code ? const Icon(Icons.check_circle, color: C.bahi) : null,
          onTap: () {
            s.setLang(l.code);
            s.dataVersion++;
            Navigator.pop(c);
          },
        ),
    ]),
  );
}

Future<void> showBusinessSheet(BuildContext context) {
  final s = SessionScope.read(context);
  return _sheet(
    context,
    (c) => StatefulBuilder(
      builder: (c, setLocal) => Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text(s.t('switch_business'), style: txt(20, weight: FontWeight.w700)),
        const SizedBox(height: 10),
        Flexible(
          child: ListView(shrinkWrap: true, children: [
            for (final b in s.businesses)
              Card(
                elevation: 0,
                color: C.sheet,
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(14),
                  side: BorderSide(color: b.id == s.bizId ? C.ink : C.rule, width: b.id == s.bizId ? 2 : 1),
                ),
                child: ListTile(
                  leading: Icon(bizIcon(b.type), color: C.bahi),
                  title: Text(b.name, style: txt(16, weight: FontWeight.w600)),
                  subtitle: Text(s.typeLabel(b.type), style: txt(13, color: C.ink3)),
                  onTap: () {
                    s.switchTo(b.id);
                    Navigator.pop(c);
                  },
                ),
              ),
          ]),
        ),
        if (s.meta?['demo_mode'] == true)
          Padding(
            padding: const EdgeInsets.only(top: 10),
            child: OutlinedButton(
              onPressed: () async {
                await s.openDemoBusinesses();
                setLocal(() {});
              },
              child: Text(s.t('or_demo')),
            ),
          ),
      ]),
    ),
  );
}

Future<void> showSettingsSheet(BuildContext context) {
  final s = SessionScope.read(context);
  final voice = (s.meta?['voice'] as Map?) ?? const {};
  return _sheet(
    context,
    (c) => StatefulBuilder(
      builder: (c, setLocal) => Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text(s.t('settings'), style: txt(20, weight: FontWeight.w700)),
        SwitchListTile(
          value: s.speakReplies,
          activeColor: C.bahi,
          title: Text(s.t('speak_replies'), style: txt(16)),
          onChanged: (v) async {
            await s.setSpeak(v);
            setLocal(() {});
          },
        ),
        ListTile(
          title: Text(s.t('language'), style: txt(16)),
          subtitle: Text(langOf(s.lang).native),
          onTap: () {
            Navigator.pop(c);
            showLanguageSheet(context);
          },
        ),
        ListTile(
          title: Text(s.t('switch_business'), style: txt(16)),
          subtitle: Text(s.biz?.name ?? ''),
          onTap: () {
            Navigator.pop(c);
            showBusinessSheet(context);
          },
        ),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(s.t('wispr_help_title'), style: txt(15, weight: FontWeight.w600)),
            const SizedBox(height: 4),
            Text(s.t('wispr_help_body'), style: txt(13.5, color: C.ink2)),
            const SizedBox(height: 10),
            Text('Understanding: ${voice['understanding'] ?? ''} · Speech in: ${voice['stt'] ?? ''} · out: ${voice['tts'] ?? ''}',
                style: txt(12, color: C.ink3)),
          ]),
        ),
        const SizedBox(height: 6),
        OutlinedButton(
          onPressed: () {
            Navigator.pop(c);
            s.signOut();
          },
          child: Text(s.t('sign_out')),
        ),
      ]),
    ),
  );
}

/// Shown while the phone listens: a breathing mic, a live waveform, and the words as they are heard.
class ListeningSheet extends StatefulWidget {
  const ListeningSheet({super.key, required this.heard, required this.language, required this.onStop, required this.t});
  final ValueNotifier<String> heard;
  final String language;
  final VoidCallback onStop;
  final String Function(String key) t;

  @override
  State<ListeningSheet> createState() => _ListeningSheetState();
}

class _ListeningSheetState extends State<ListeningSheet> {
  final _level = ValueNotifier<double>(.15);
  Timer? _decay;
  bool _stopping = false;

  @override
  void initState() {
    super.initState();
    widget.heard.addListener(_onWords);
    // the waveform settles when nothing new is heard
    _decay = Timer.periodic(const Duration(milliseconds: 90), (_) => _level.value = (_level.value * .9).clamp(.15, 1.0));
  }

  void _onWords() => _level.value = 1;

  @override
  void dispose() {
    widget.heard.removeListener(_onWords);
    _decay?.cancel();
    _level.dispose();
    super.dispose();
  }

  void _finish() {
    if (_stopping) return;
    setState(() => _stopping = true);
    widget.onStop();
    Future.delayed(const Duration(milliseconds: 220), () {
      if (mounted) Navigator.of(context).maybePop();
    });
  }

  @override
  Widget build(BuildContext context) {
    const soft = Color(0xFFCFE8C4);
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(24, 18, 24, 22),
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Container(width: 40, height: 4, decoration: BoxDecoration(color: soft.withAlpha(90), borderRadius: BorderRadius.circular(4))),
          const SizedBox(height: 14),
          Text('${widget.t('listening')} · ${widget.language}', style: txt(14, weight: FontWeight.w600, color: soft)),
          const SizedBox(height: 6),
          GestureDetector(
            onTap: _finish,
            child: AnimatedScale(
              scale: _stopping ? .86 : 1,
              duration: Motion.fast,
              curve: Curves.easeOut,
              child: Breathe(
                size: 108,
                child: Container(
                  width: 108,
                  height: 108,
                  decoration: const BoxDecoration(shape: BoxShape.circle, color: C.lime),
                  child: Icon(_stopping ? Icons.check : Icons.mic, color: C.parsley, size: 42),
                ),
              ),
            ),
          ),
          Waveform(level: _level),
          const SizedBox(height: 14),
          ConstrainedBox(
            constraints: const BoxConstraints(minHeight: 64),
            child: ValueListenableBuilder<String>(
              valueListenable: widget.heard,
              builder: (_, v, __) => AnimatedSwitcher(
                duration: Motion.fast,
                child: Text(
                  v.isEmpty ? widget.t('rec_speak_now') : v,
                  key: ValueKey(v.isEmpty),
                  textAlign: TextAlign.center,
                  style: txt(v.isEmpty ? 18 : 22, weight: FontWeight.w500, color: v.isEmpty ? soft : Colors.white, height: 1.4),
                ),
              ),
            ),
          ),
          const SizedBox(height: 14),
          Text(widget.t('rec_tap_done'), style: txt(13, color: soft)),
          const SizedBox(height: 10),
          SizedBox(
            width: double.infinity,
            child: FilledButton(
              style: FilledButton.styleFrom(backgroundColor: C.lime, foregroundColor: C.parsley),
              onPressed: _finish,
              child: Text(widget.t('rec_done'), style: txt(17, weight: FontWeight.w700, color: C.parsley)),
            ),
          ),
        ]),
      ),
    );
  }
}
