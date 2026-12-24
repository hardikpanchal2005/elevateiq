from PIL import Image

from backend.scripts.trial_flux import load_and_resize_image, resize_image


def test_resize_image_fits_inside_512_pixels_without_changing_aspect_ratio():
    image = Image.new("RGB", (1024, 768))

    resized = resize_image(image)

    assert resized.size == (511, 383)
    assert resized.width < 512
    assert resized.height < 512


def test_resize_image_does_not_enlarge_smaller_images():
    image = Image.new("RGB", (320, 240))

    resized = resize_image(image)

    assert resized.size == (320, 240)


def test_load_and_resize_image_applies_exif_orientation(tmp_path):
    image_path = tmp_path / "rotated.jpg"
    image = Image.new("RGB", (40, 20))
    exif = image.getexif()
    exif[274] = 6
    image.save(image_path, exif=exif)

    loaded = load_and_resize_image(image_path)

    assert loaded.size == (20, 40)
