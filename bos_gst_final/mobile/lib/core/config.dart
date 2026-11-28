/// Where the app finds the BOS API.
///
/// Pass it at build time:
///   flutter run --dart-define=BOS_API=https://bos-api-xxxxx-el.a.run.app
/// The default reaches a laptop running `make dev` from the Android emulator.
const String kApiBase = String.fromEnvironment('BOS_API', defaultValue: 'http://10.0.2.2:8080');
