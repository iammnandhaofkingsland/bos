import 'package:flutter/material.dart';

/// The prominent disclosure Google Play asks for: shown inside the app, in the owner's language, before
/// Android's own permission prompt. It says what is read, why, what is sent, and that it can be switched off.
/// The words come from the web app (ui_strings.json), so they match the language the owner chose.
Future<bool> showDisclosure(BuildContext context, Map<String, dynamic> words, String kind) async {
  final title = (words['title'] as String?) ?? 'Read UPI payment messages?';
  final body = (words['body'] as String?) ??
      (kind == 'sms'
          ? 'BOS reads SMS from your bank only when they say money came in by UPI. It sends the amount, the payer\'s '
              'name, the UPI reference and the time to your BOS account, and adds the payment to today\'s sales. '
              'OTPs, debits, balances and personal messages are never read past the first check and never leave '
              'your phone. You can switch this off at any time in BOS or in Android Settings.'
          : 'BOS reads payment alerts from PhonePe, Paytm, Google Pay and BharatPe only. It sends the amount, the '
              'payer\'s name, the UPI reference and the time to your BOS account. Alerts from every other app are '
              'ignored. You can switch this off at any time in BOS or in Android Settings.');
  final agree = (words['agree'] as String?) ?? 'Agree and continue';
  final cancel = (words['cancel'] as String?) ?? 'Not now';
  final ok = await showDialog<bool>(
    context: context,
    barrierDismissible: false,
    builder: (ctx) => AlertDialog(
      backgroundColor: const Color(0xFF16161B),
      title: Text(title, style: const TextStyle(fontWeight: FontWeight.w700)),
      content: SingleChildScrollView(child: Text(body, style: const TextStyle(height: 1.45))),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(cancel)),
        FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(agree)),
      ],
    ),
  );
  return ok ?? false;
}
