/// Indian number formatting: 1,26,000 rather than 126,000.
String inr(num? value) {
  if (value == null) return '0';
  final neg = value < 0;
  var s = value.abs().round().toString();
  if (s.length > 3) {
    final last = s.substring(s.length - 3);
    var head = s.substring(0, s.length - 3);
    final parts = <String>[];
    while (head.length > 2) {
      parts.insert(0, head.substring(head.length - 2));
      head = head.substring(0, head.length - 2);
    }
    if (head.isNotEmpty) parts.insert(0, head);
    s = '${parts.join(',')},$last';
  }
  return '${neg ? '−' : ''}$s';
}

String rupees(num? value) => '₹${inr(value)}';

/// Short money for tight spaces: 3.1L, 12k, 1.2Cr.
String shortMoney(num value) {
  final a = value.abs();
  if (a >= 1e7) return '${(value / 1e7).toStringAsFixed(1)}Cr';
  if (a >= 1e5) return '${(value / 1e5).toStringAsFixed(1)}L';
  if (a >= 1e3) return '${(value / 1e3).toStringAsFixed(a >= 1e4 ? 0 : 1)}k';
  return value.round().toString();
}

String qty(num? q) {
  if (q == null) return '';
  if (q == q.roundToDouble()) return q.round().toString();
  return q.toStringAsFixed(2).replaceAll(RegExp(r'0+$'), '').replaceAll(RegExp(r'\.$'), '');
}

double asDouble(Object? v) => v is num ? v.toDouble() : double.tryParse('$v') ?? 0;
int asInt(Object? v) => v is num ? v.round() : int.tryParse('$v') ?? 0;
