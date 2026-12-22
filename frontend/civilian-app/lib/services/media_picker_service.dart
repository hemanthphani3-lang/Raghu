import 'package:image_picker/image_picker.dart';

class PickedHazardPhoto {
  const PickedHazardPhoto({
    required this.filename,
    required this.mimeType,
    required this.bytes,
    this.localPath,
  });

  final String filename;
  final String mimeType;
  final List<int> bytes;
  final String? localPath;
}

abstract class CivilianMediaPickerService {
  Future<PickedHazardPhoto?> pickSinglePhoto({required bool fromCamera});
}

class ImagePickerMediaService implements CivilianMediaPickerService {
  ImagePickerMediaService({ImagePicker? picker}) : _picker = picker ?? ImagePicker();

  final ImagePicker _picker;

  @override
  Future<PickedHazardPhoto?> pickSinglePhoto({required bool fromCamera}) async {
    final xfile = await _picker.pickImage(
      source: fromCamera ? ImageSource.camera : ImageSource.gallery,
      maxWidth: 1600,
      maxHeight: 1600,
      imageQuality: 85,
    );
    if (xfile == null) return null;
    final bytes = await xfile.readAsBytes();
    final lower = xfile.name.toLowerCase();
    final mime = lower.endsWith('.png')
        ? 'image/png'
        : (lower.endsWith('.webp') ? 'image/webp' : 'image/jpeg');
    return PickedHazardPhoto(
      filename: xfile.name,
      mimeType: mime,
      bytes: bytes,
      localPath: xfile.path,
    );
  }
}
