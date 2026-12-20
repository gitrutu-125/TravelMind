import 'package:flutter/material.dart';
import '../../main.dart' show authService, savedTripsRevision;
import '../trip/itinerary_result_screen.dart';

class SavedTripsScreen extends StatefulWidget {
  const SavedTripsScreen({super.key});

  @override
  State<SavedTripsScreen> createState() => _SavedTripsScreenState();
}

class _SavedTripsScreenState extends State<SavedTripsScreen> {
  static const Color primary = Color(0xFF5146C8);
  bool _loading = true;
  String? _error;
  List<Map<String, dynamic>> _trips = [];

  @override
  void initState() {
    super.initState();
    savedTripsRevision.addListener(_load);
    _load();
  }

  @override
  void dispose() {
    savedTripsRevision.removeListener(_load);
    super.dispose();
  }

  Future<void> _load() async {
    setState(() { _loading = true; _error = null; });
    try {
      final trips = await authService.getSavedTrips();
      if (mounted) setState(() { _trips = trips; _loading = false; });
    } catch (error) {
      if (mounted) setState(() { _error = error.toString(); _loading = false; });
    }
  }

  Future<void> _delete(Map<String, dynamic> trip) async {
    final confirmed = await showDialog<bool>(context: context, builder: (context) => AlertDialog(
      title: const Text('Delete saved trip?'),
      content: Text('Remove the trip to ${trip['destination']} from your collection?'),
      actions: [TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')), TextButton(onPressed: () => Navigator.pop(context, true), child: const Text('Delete'))],
    ));
    if (confirmed != true) return;
    try {
      await authService.deleteSavedTrip(trip['id'] as int);
      if (mounted) setState(() => _trips.remove(trip));
    } catch (error) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Could not delete trip: $error')));
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        backgroundColor: Theme.of(context).scaffoldBackgroundColor,
        appBar: AppBar(title: Text('Saved Trips', style: TextStyle(fontWeight: FontWeight.bold, color: Theme.of(context).colorScheme.onSurface)), backgroundColor: Theme.of(context).colorScheme.surface, elevation: 0),
        body: SafeArea(child: _loading
            ? const Center(child: CircularProgressIndicator(color: primary))
            : _error != null
                ? Center(child: Padding(padding: const EdgeInsets.all(24), child: Column(mainAxisSize: MainAxisSize.min, children: [Text('Unable to load saved trips. $_error', textAlign: TextAlign.center), const SizedBox(height: 12), ElevatedButton(onPressed: _load, child: const Text('Retry'))])))
                : _trips.isEmpty
                    ? _emptyState()
                    : ListView(padding: const EdgeInsets.all(20), children: [
                        Text('Your Travel Collection ✈️', style: TextStyle(fontSize: 23, fontWeight: FontWeight.bold, color: Theme.of(context).colorScheme.onSurface)),
                        const SizedBox(height: 8),
                        Text('Keep your favourite travel plans in one place.', style: TextStyle(fontSize: 13, color: Colors.grey.shade600)),
                        const SizedBox(height: 20),
                        ..._trips.map(_tripCard),
                      ])),
      );

  Widget _tripCard(Map<String, dynamic> trip) {
    final itinerary = trip['itinerary'] is Map
        ? Map<String, dynamic>.from(trip['itinerary'] as Map)
        : <String, dynamic>{};
    return Card(
      color: Theme.of(context).colorScheme.surface,
      margin: const EdgeInsets.only(bottom: 14),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18)),
      child: ListTile(
        contentPadding: const EdgeInsets.symmetric(horizontal: 17, vertical: 8),
        leading: const CircleAvatar(backgroundColor: Color(0xFFECEAFF), child: Icon(Icons.luggage_rounded, color: primary)),
        title: Text(trip['destination']?.toString() ?? 'Saved trip', style: TextStyle(fontWeight: FontWeight.bold, color: Theme.of(context).colorScheme.onSurface)),
        subtitle: const Text('Tap to view your itinerary'),
        trailing: IconButton(tooltip: 'Delete trip', icon: const Icon(Icons.delete_outline, color: Colors.redAccent), onPressed: () => _delete(trip)),
        onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => ItineraryResultScreen(itinerary: itinerary))),
      ),
    );
  }

  Widget _emptyState() => ListView(padding: const EdgeInsets.all(20), children: [
        Text('Your Travel Collection ✈️', style: TextStyle(fontSize: 23, fontWeight: FontWeight.bold, color: Theme.of(context).colorScheme.onSurface)),
        const SizedBox(height: 8),
        const Text('Keep your favourite travel plans in one place.'),
        const SizedBox(height: 100),
        const Icon(Icons.bookmark_border_rounded, size: 75, color: primary),
        const SizedBox(height: 18),
        Text('No Saved Trips Yet', textAlign: TextAlign.center, style: TextStyle(fontSize: 20, fontWeight: FontWeight.bold, color: Theme.of(context).colorScheme.onSurface)),
        const SizedBox(height: 8),
        const Text('Your saved itineraries will appear here.', textAlign: TextAlign.center, style: TextStyle(color: Colors.grey)),
      ]);
}
