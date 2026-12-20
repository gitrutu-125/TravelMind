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
  late Future<Map<String, dynamic>> _data;
  final ApiService _api = ApiService();
  @override
  void initState() { super.initState(); _load(); }
  void _load() => _data = _api.getPublic('/trips/explore?destination=${Uri.encodeQueryComponent(widget.destination)}');

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: const Color(0xFFF8F8FF),
    appBar: AppBar(title: Text(widget.destination), backgroundColor: Colors.white, foregroundColor: const Color(0xFF17165C)),
    body: FutureBuilder<Map<String, dynamic>>(
      future: _data,
      builder: (context, snapshot) {
        if (snapshot.connectionState != ConnectionState.done) return const Center(child: CircularProgressIndicator());
        if (snapshot.hasError) return Center(child: Padding(padding: const EdgeInsets.all(24), child: Column(mainAxisSize: MainAxisSize.min, children: [const Text('Destination information is unavailable right now.'), const SizedBox(height: 12), OutlinedButton(onPressed: () => setState(_load), child: const Text('Retry'))])));
        final data = snapshot.data!;
        final discovered = data['place_discovery'] as Map? ?? {};
        final rawPlaces = discovered['places'] as List? ?? const [];
        final places = rawPlaces.whereType<Map>().toList();
        return ListView(padding: const EdgeInsets.all(18), children: [
          Text(widget.destination, style: const TextStyle(fontSize: 25, fontWeight: FontWeight.bold, color: Color(0xFF17165C))),
          const SizedBox(height: 8),
          Text('${widget.state} · ${((data['location'] as Map?)?['formatted']?.toString() ?? widget.destination)}'),
          const SizedBox(height: 20),
          _section('Overview', data['overview']?.toString() ?? 'A verified overview is not available.'),
          if (places.isEmpty) _section('Nearby places', 'No verified place results were returned for this destination.'),
          _section('Popular attractions', _category(places, const ['attraction','historic','viewpoint','beach','natural'])),
          _section('Hotels and accommodation', _category(places, const ['accommodation'])),
          _section('Restaurants and food', _category(places, const ['food','restaurant','catering'])),
          _section('Activities and experiences', _category(places, const ['park','viewpoint','beach','other'])),
          _section('Local culture', data['culture']?.toString() ?? 'Culture information is not available from the current verified data sources.'),
          _section('Famous local food', data['local_food']?.toString() ?? 'Local food information is not available from the current verified data sources.'),
          _section('Best time to visit', data['best_time_to_visit']?.toString() ?? 'Seasonal information is not available from the current verified data sources.'),
          _section('Travel tips', data['travel_tips']?.toString() ?? 'Travel tips are not available from the current verified data sources.'),
        ]);
      },
    ),
  );

  String _category(List<Map> places, List<String> keys) {
    final matches = places.where((p) {
      final category = (p['category'] ?? p['categories'] ?? '').toString().toLowerCase();
      return keys.any(category.contains);
    }).map((p) => (p['name'] ?? p['address_line1'] ?? '').toString()).where((s) => s.isNotEmpty).toSet().toList();
    return matches.isEmpty ? 'No verified places are currently available.' : matches.join('\n');
  }

  Widget _section(String title, String body) => Card(
    margin: const EdgeInsets.only(bottom: 12),
    color: Colors.white,
    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(15)),
    child: Padding(padding: const EdgeInsets.all(16), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text(title, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold, color: Color(0xFF5146C8))), const SizedBox(height: 8), Text(body)])),
  );
}
