import 'package:flutter/material.dart';
import '../../services/api_service.dart';

class DestinationScreen extends StatefulWidget {
  final String destination;
  final String state;
  const DestinationScreen({super.key, required this.destination, required this.state});

  @override
  State<DestinationScreen> createState() => _DestinationScreenState();
}

class _DestinationScreenState extends State<DestinationScreen> {
  static const primary = Color(0xFF5146C8);
  late Future<Map<String, dynamic>> _data;
  final ApiService _api = ApiService();

  @override
  void initState() {
    super.initState();
    _data = _load();
  }

  Future<Map<String, dynamic>> _load() => _api.getPublic(
        '/trips/explore?destination=${Uri.encodeQueryComponent(widget.destination)}',
      );

  void _retry() => setState(() => _data = _load());

  @override
  Widget build(BuildContext context) => Scaffold(
        backgroundColor: Theme.of(context).scaffoldBackgroundColor,
        appBar: AppBar(title: Text(widget.destination)),
        body: FutureBuilder<Map<String, dynamic>>(
          future: _data,
          builder: (context, snapshot) {
            if (snapshot.connectionState != ConnectionState.done) {
              return const Center(child: CircularProgressIndicator());
            }
            if (snapshot.hasError) {
              return Center(child: Padding(
                padding: const EdgeInsets.all(24),
                child: Column(mainAxisSize: MainAxisSize.min, children: [
                  const Icon(Icons.cloud_off_outlined, size: 42, color: primary),
                  const SizedBox(height: 12),
                  const Text('Destination information could not be loaded.', textAlign: TextAlign.center),
                  const SizedBox(height: 6),
                  Text(snapshot.error.toString(), textAlign: TextAlign.center, style: Theme.of(context).textTheme.bodySmall),
                  const SizedBox(height: 12),
                  OutlinedButton(onPressed: _retry, child: const Text('Retry')),
                ]),
              ));
            }

            final data = snapshot.data ?? const <String, dynamic>{};
            final location = data['location'] is Map
                ? Map<String, dynamic>.from(data['location'] as Map)
                : <String, dynamic>{};
            final discovered = data['place_discovery'] is Map
                ? Map<String, dynamic>.from(data['place_discovery'] as Map)
                : <String, dynamic>{};
            final places = (discovered['places'] is List ? discovered['places'] as List : const [])
                .whereType<Map>()
                .map((place) => Map<String, dynamic>.from(place))
                .toList();
            final address = location['formatted_address'] ?? location['formatted'] ?? widget.destination;

            return ListView(padding: const EdgeInsets.all(18), children: [
              Text(widget.destination, style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.bold, color: primary)),
              const SizedBox(height: 6),
              Text('$address', style: Theme.of(context).textTheme.bodyMedium),
              const SizedBox(height: 16),
              _section(context, 'Overview', data['overview']),
              _placesSection(context, 'Nearby places', places),
              _categorySection(context, 'Popular attractions', places, const ['attraction', 'historic', 'viewpoint', 'beach', 'natural']),
              _categorySection(context, 'Hotels and accommodation', places, const ['accommodation', 'hotel']),
              _categorySection(context, 'Restaurants and food', places, const ['food', 'restaurant', 'catering']),
              _categorySection(context, 'Parks and viewpoints', places, const ['park', 'viewpoint', 'natural']),
              _section(context, 'Local culture', data['culture']),
              _section(context, 'Famous local food', data['local_food']),
              _section(context, 'Best time to visit', data['best_time_to_visit']),
              _section(context, 'Travel tips', data['travel_tips']),
              if (discovered['attribution'] != null)
                Padding(padding: const EdgeInsets.only(top: 4), child: Text('${discovered['attribution']}', style: Theme.of(context).textTheme.bodySmall)),
            ]);
          },
        ),
      );

  Widget _section(BuildContext context, String title, dynamic value) {
    final text = value?.toString().trim();
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: Padding(padding: const EdgeInsets.all(16), child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title, style: Theme.of(context).textTheme.titleMedium?.copyWith(color: primary, fontWeight: FontWeight.bold)),
          const SizedBox(height: 7),
          Text(text == null || text.isEmpty || text == 'None'
              ? 'Information is not currently available.'
              : text),
        ],
      )),
    );
  }

  Widget _categorySection(BuildContext context, String title, List<Map<String, dynamic>> places, List<String> categories) {
    final matches = places.where((place) {
      final category = '${place['category'] ?? ''} ${place['categories'] ?? ''}'.toLowerCase();
      return categories.any(category.contains);
    }).toList();
    return _placesSection(context, title, matches);
  }

  Widget _placesSection(BuildContext context, String title, List<Map<String, dynamic>> places) {
    if (places.isEmpty && title != 'Nearby places') {
      return const SizedBox.shrink();
    }
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: Padding(padding: const EdgeInsets.all(16), child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title, style: Theme.of(context).textTheme.titleMedium?.copyWith(color: primary, fontWeight: FontWeight.bold)),
          const SizedBox(height: 6),
          if (places.isEmpty)
            const Text('No verified place results are currently available.')
          else
            ...places.take(title == 'Nearby places' ? 15 : 8).map((place) => ListTile(
              contentPadding: EdgeInsets.zero,
              leading: const Icon(Icons.place_outlined, color: primary),
              title: Text((place['name'] ?? 'Unnamed place').toString()),
              subtitle: Text([
                if (place['category'] != null) place['category'].toString(),
                if (place['address'] != null) place['address'].toString(),
              ].join(' · ')),
            )),
        ],
      )),
    );
  }
}
