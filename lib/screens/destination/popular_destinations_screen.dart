import 'package:flutter/material.dart';
import 'destination_screen.dart';

class PopularDestinationsScreen extends StatefulWidget {
  final List<Map<String, dynamic>> destinations;
  final Map<String, String> images;

  const PopularDestinationsScreen({
    super.key,
    required this.destinations,
    required this.images,
  });

  @override
  State<PopularDestinationsScreen> createState() => _PopularDestinationsScreenState();
}

class _PopularDestinationsScreenState extends State<PopularDestinationsScreen> {
  static const Color primary = Color(0xFF5146C8);
  final TextEditingController _search = TextEditingController();
  String _query = '';
  String _selectedState = 'All states';

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final places = widget.destinations.where((place) {
      final q = _query.toLowerCase();
      final matchesSearch = (place['name'] as String).toLowerCase().contains(q) ||
          (place['state'] as String).toLowerCase().contains(q) ||
          (place['category'] as String).toLowerCase().contains(q);
      return matchesSearch &&
          (_selectedState == 'All states' || place['state'] == _selectedState);
    }).toList()
      ..sort((a, b) => (a['state'] as String).compareTo(b['state'] as String));
    final grouped = <String, List<Map<String, dynamic>>>{};
    for (final place in places) {
      grouped.putIfAbsent(place['state'] as String, () => []).add(place);
    }
    final states = widget.destinations
        .map((place) => place['state'] as String)
        .toSet()
        .toList()
      ..sort();

    return Scaffold(
      backgroundColor: Theme.of(context).scaffoldBackgroundColor,
      appBar: AppBar(
        title: const Text('Popular Destinations', style: TextStyle(fontWeight: FontWeight.bold)),
        backgroundColor: Theme.of(context).colorScheme.surface,
        foregroundColor: Theme.of(context).colorScheme.onSurface,
        elevation: 0,
      ),
      body: Column(children: [
        Padding(
          padding: const EdgeInsets.all(16),
          child: TextField(
            controller: _search,
            onChanged: (value) => setState(() => _query = value.trim()),
            decoration: InputDecoration(
              hintText: 'Search destination or state',
              prefixIcon: const Icon(Icons.search, color: primary),
              suffixIcon: _query.isEmpty ? null : IconButton(
                icon: const Icon(Icons.clear),
                onPressed: () { _search.clear(); setState(() => _query = ''); },
              ),
              filled: true,
              fillColor: Theme.of(context).colorScheme.surface,
              border: OutlineInputBorder(borderRadius: BorderRadius.circular(15), borderSide: BorderSide.none),
            ),
          ),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 10),
          child: DropdownButtonFormField<String>(
            initialValue: _selectedState,
            decoration: InputDecoration(
              labelText: 'Filter by state',
              border: OutlineInputBorder(),
              filled: true,
              fillColor: Theme.of(context).colorScheme.surface,
            ),
            items: ['All states', ...states]
                .map((state) => DropdownMenuItem(value: state, child: Text(state)))
                .toList(),
            onChanged: (state) {
              if (state != null) setState(() => _selectedState = state);
            },
          ),
        ),
        Expanded(
          child: places.isEmpty
              ? const Center(child: Text('No destinations found'))
              : ListView(
                  padding: const EdgeInsets.fromLTRB(16, 0, 16, 20),
                  children: grouped.entries.map((entry) => Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 10),
                        child: Text(entry.key, style: TextStyle(fontSize: 17, fontWeight: FontWeight.bold, color: Theme.of(context).colorScheme.onSurface)),
                      ),
                      GridView.builder(
                        shrinkWrap: true,
                        physics: const NeverScrollableScrollPhysics(),
                        itemCount: entry.value.length,
                        gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                          crossAxisCount: 2,
                          crossAxisSpacing: 12,
                          mainAxisSpacing: 12,
                          childAspectRatio: 1.02,
                        ),
                        itemBuilder: (context, index) {
                          final place = entry.value[index];
                          final image = widget.images[place['name']];
                          return GestureDetector(
                            onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => DestinationScreen(destination: place['name'] as String, state: place['state'] as String))),
                            child: Card(
                            clipBehavior: Clip.antiAlias,
                            elevation: 2,
                            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
                            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                              Expanded(child: image == null
                                  ? const ColoredBox(color: Color(0xFFECEAFF), child: Icon(Icons.landscape_rounded, color: primary, size: 42))
                                  : Image.network(image, fit: BoxFit.cover, errorBuilder: (_, _, _) => const ColoredBox(color: Color(0xFFECEAFF), child: Icon(Icons.landscape_rounded, color: primary, size: 42)))),
                              Padding(
                                padding: const EdgeInsets.fromLTRB(10, 8, 8, 9),
                                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                                  Text(place['name'] as String, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontWeight: FontWeight.bold)),
                                  Text(place['state'] as String, maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: 12, color: Colors.grey.shade600)),
                                  Text('${place['category']} · ${place['subtitle']}', maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: 10, color: Colors.grey.shade600)),
                                ]),
                              ),
                            ]),
                          ));
                        },
                      ),
                    ],
                  )).toList(),
                ),
        ),
      ]),
    );
  }
}
