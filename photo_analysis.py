"""
Measure a photo and turn those measurements into plain-language advice.

Nothing in this file contacts the internet. Pillow reads the pixels
(brightness, contrast, color, sharpness, and crop) and we map the
numbers to short tips a beginner can try on the next shot.

Pixel values run from 0 (black) to 255 (white).
"""

from PIL import Image, ImageDraw, ImageFilter, ImageOps, ImageStat, ExifTags


DARK_SHADOW = 12
BLOWN_HIGHLIGHT = 245


def clamp(value, low=0, high=100):
    """Keep a score inside 0–100."""
    return max(low, min(high, int(round(value))))


def flatten_to_rgb(image):
    """Make every photo a normal RGB image, including phone PNGs with transparency."""
    if image.mode == "RGBA":
        background = Image.new("RGB", image.size, (255, 255, 255))
        background.paste(image, mask=image.split()[-1])
        return background
    if image.mode != "RGB":
        return image.convert("RGB")
    return image


def prepare_upload(uploaded_file):
    """
    Open a file from the upload button.

    Returns (image, exif, original_width, original_height).
    Large photos are shrunk so the review stays quick.
    """
    raw = Image.open(uploaded_file)
    raw.load()
    exif = raw.getexif()
    view = ImageOps.exif_transpose(raw)
    rgb = flatten_to_rgb(view)
    width, height = rgb.size
    rgb.thumbnail((1400, 1400))
    return rgb, exif, width, height


def make_sample_portrait():
    """Build a simple stand-in portrait so the app can be tried with no file."""
    image = Image.new("RGB", (900, 1200), (214, 196, 176))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 900, 430), fill=(168, 186, 198))
    draw.ellipse((180, 160, 760, 1120), fill=(186, 132, 104))
    draw.ellipse((300, 230, 620, 620), fill=(228, 184, 154))
    draw.ellipse((360, 330, 445, 420), fill=(72, 56, 48))
    draw.ellipse((500, 330, 585, 420), fill=(72, 56, 48))
    draw.polygon([(120, 1200), (390, 700), (760, 1200)], fill=(92, 58, 52))
    grain = Image.effect_noise(image.size, 10).convert("L")
    image = Image.blend(image, Image.merge("RGB", (grain, grain, grain)), 0.08)
    image.thumbnail((1400, 1400))
    return image


def _channel_means(image):
    red, green, blue = ImageStat.Stat(image).mean
    return red, green, blue


def _tone_stats(image):
    """Brightness, contrast, and how much of the photo is crushed or blown out."""
    gray = image.convert("L")
    histogram = gray.histogram()
    total = sum(histogram) or 1
    brightness = sum(level * count for level, count in enumerate(histogram)) / total
    variance = sum((level - brightness) ** 2 * count for level, count in enumerate(histogram)) / total
    contrast = variance ** 0.5
    shadow_pct = 100 * sum(histogram[: DARK_SHADOW + 1]) / total
    highlight_pct = 100 * sum(histogram[BLOWN_HIGHLIGHT:]) / total
    return brightness, contrast, shadow_pct, highlight_pct


def _sharpness(image):
    """
    A simple stand-in for focus.

    FIND_EDGES lights up borders. A blurry photo has faint borders,
    so the average edge brightness stays low.
    """
    edges = image.convert("L").filter(ImageFilter.FIND_EDGES)
    return ImageStat.Stat(edges).mean[0]


def _pixels(image):
    """Read pixel values. Pillow 13 renamed getdata to get_flattened_data."""
    reader = getattr(image, "get_flattened_data", None)
    if reader is not None:
        return list(reader())
    return list(image.getdata())


def _visual_weight(image):
    """
    Where the bright part of the photo sits, from 0 to 1.

    x = 0 is the left edge, y = 0 is the top. This is only a hint
    about balance. It is not object detection.
    """
    small = image.convert("L").resize((48, 48))
    pixels = _pixels(small)
    width, height = small.size
    weight_sum = 0.0
    x_sum = 0.0
    y_sum = 0.0
    for index, value in enumerate(pixels):
        # Dark pixels add almost no weight. Bright areas pull the average.
        weight = value / 255
        weight_sum += weight
        x_sum += (index % width) * weight
        y_sum += (index // width) * weight
    if weight_sum == 0:
        return 0.5, 0.5
    return (x_sum / weight_sum) / (width - 1), (y_sum / weight_sum) / (height - 1)


def _crop_fill(image):
    """
    How much of the frame differs from the corners.

    Busy backgrounds make this less reliable. Treat it as "tight or loose",
    not as a count of people.
    """
    small = image.convert("RGB").resize((64, 64))
    pixels = _pixels(small)
    width, height = small.size
    corners = [pixels[0], pixels[width - 1], pixels[(height - 1) * width], pixels[-1]]
    background = tuple(sum(corner[channel] for corner in corners) / 4 for channel in range(3))
    different = 0
    for pixel in pixels:
        distance = sum((pixel[channel] - background[channel]) ** 2 for channel in range(3)) ** 0.5
        if distance > 42:
            different += 1
    return different / len(pixels)


def _as_float(value):
    if isinstance(value, (tuple, list)):
        if not value:
            return None
        value = value[0]
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _format_shutter(value):
    number = _as_float(value)
    if number is None or number <= 0:
        return None
    if number >= 1:
        return f"{number:.1f} s"
    return f"1/{max(1, round(1 / number))} s"


def _format_aperture(value):
    number = _as_float(value)
    if number is None or number <= 0:
        return None
    text = f"{number:.1f}".rstrip("0").rstrip(".")
    return f"f/{text}"


def read_saved_settings(exif):
    """Pull camera settings out of the photo file, when the camera stored them."""
    if not exif:
        return {}
    named = {}
    for tag_id, value in exif.items():
        named[ExifTags.TAGS.get(tag_id, str(tag_id))] = value

    saved = {}
    aperture = _format_aperture(named.get("FNumber"))
    shutter = _format_shutter(named.get("ExposureTime"))
    iso = _as_float(named.get("ISOSpeedRatings"))
    focal = _as_float(named.get("FocalLength"))
    model = named.get("Model")
    if aperture:
        saved["Aperture"] = aperture
    if shutter:
        saved["Shutter"] = shutter
    if iso:
        saved["ISO"] = str(int(round(iso)))
    if focal:
        saved["Focal length"] = f"{focal:.0f} mm"
    if isinstance(model, str) and model.strip():
        saved["Camera"] = model.strip()
    return saved


def _lighting_copy(brightness, contrast, shadow_pct, highlight_pct, warmth):
    if brightness < 55:
        headline = "Very dark"
    elif brightness < 90:
        headline = "Low and moody"
    elif brightness < 165:
        headline = "Balanced"
    elif brightness < 200:
        headline = "Bright"
    else:
        headline = "Extremely bright"

    if warmth > 18:
        color = "warm"
    elif warmth < -18:
        color = "cool"
    else:
        color = "neutral"

    summary = (
        f"Average brightness is {brightness:.0f} out of 255, so the light reads as {headline.lower()}. "
        f"Color is {color}."
    )

    tips = []
    if highlight_pct > 4:
        tips.append(
            f"{highlight_pct:.0f}% of the pixels are nearly white. "
            "Lower the exposure about one stop, or turn the subject slightly away from the brightest light."
        )
    if shadow_pct > 18:
        tips.append(
            f"{shadow_pct:.0f}% of the pixels are nearly black. "
            "Move closer to a window, add a lamp, or lift the shadows when you edit."
        )
    if contrast < 28:
        tips.append(
            "Tones sit close together, so the photo can look flat. "
            "Choose a background that is clearly lighter or darker than the subject."
        )
    elif contrast > 78 and highlight_pct <= 4:
        tips.append(
            "Light and dark are far apart. Open shade, or a white wall used as a reflector, softens that gap."
        )
    if warmth > 28:
        tips.append(
            "Red is much stronger than blue. Skin often likes that. "
            "If the room looks orange, set white balance to Daylight."
        )
    elif warmth < -22:
        tips.append(
            "Blue is stronger than red, which is common in shade. "
            "Try the Cloudy white balance, or warm the photo a little in editing."
        )
    if brightness < 95:
        tips.append(
            "The frame is dim overall. Move closer to a window, or add a lamp from the side so the face is brighter than the background."
        )
    elif brightness > 185 and highlight_pct <= 4:
        tips.append(
            "The frame is very bright. Lower the exposure a little so skin and white clothes keep some detail."
        )
    if not tips:
        tips.append("Light and color are in a comfortable range. Keep the same direction of light on the next frame.")
        tips.append("Watch the background: a bright window behind the subject will undo this balance.")
    return {
        "headline": headline,
        "summary": summary,
        "tips": tips[:3],
    }


def _place_name(x, y):
    column = "left" if x < 0.38 else "right" if x > 0.62 else "center"
    row = "upper" if y < 0.38 else "lower" if y > 0.62 else "middle"
    if column == "center" and row == "middle":
        return "near the center"
    if column == "center":
        return f"in the {row} of the frame"
    if row == "middle":
        return f"toward the {column}"
    return f"in the {row} {column}"


def _nearest_third_distance(x, y):
    power_points = ((1 / 3, 1 / 3), (1 / 3, 2 / 3), (2 / 3, 1 / 3), (2 / 3, 2 / 3))
    return min(((x - px) ** 2 + (y - py) ** 2) ** 0.5 for px, py in power_points)


def _aspect_name(width, height):
    if height == 0:
        return "Unknown"
    ratio = width / height
    known = (
        (1, "Square 1:1"),
        (0.8, "Portrait 4:5"),
        (0.75, "Portrait 3:4"),
        (2 / 3, "Portrait 2:3"),
        (4 / 3, "Standard 4:3"),
        (1.5, "Classic 3:2"),
        (16 / 9, "Wide 16:9"),
    )
    value, label = min(known, key=lambda item: abs(item[0] - ratio))
    if abs(value - ratio) <= 0.06:
        return label
    return f"{ratio:.2f}:1"


def _composition_copy(width, height, x, y):
    portrait = height > width * 1.05
    landscape = width > height * 1.05
    orientation = "Vertical" if portrait else "Horizontal" if landscape else "Square"
    place = _place_name(x, y)
    on_a_third = min(abs(x - 1 / 3), abs(x - 2 / 3)) < 0.08 or min(abs(y - 1 / 3), abs(y - 2 / 3)) < 0.08
    near_edge = x < 0.1 or x > 0.9 or y < 0.1 or y > 0.9

    if near_edge:
        headline = "Weight near the edge"
    elif on_a_third:
        headline = "Close to a third"
    elif abs(x - 0.5) < 0.08 and abs(y - 0.5) < 0.08:
        headline = "Centered and calm"
    else:
        headline = "Slightly off center"

    summary = (
        f"{orientation} frame, {_aspect_name(width, height)}. "
        f"The brighter weight sits {place}."
    )

    tips = []
    if near_edge:
        tips.append("Leave a little more room on the bright side so the subject does not feel like it is sliding out.")
    elif on_a_third:
        tips.append("This placement is close to the rule of thirds, which usually feels deliberate.")
    else:
        tips.append("A centered subject feels formal. For a looser portrait, slide the eyes toward a third.")
    if portrait:
        tips.append("Vertical frames suit one standing person. Keep a small gap above the hair.")
    elif landscape:
        tips.append("Horizontal frames have room for the place around the person. Let that space show something useful.")
    else:
        tips.append("A square crop fits a centered face or a small detail.")
    tips.append("Before you shoot, glance at the corners and remove cups, cables, and bright spots that steal attention.")
    return {
        "headline": headline,
        "summary": summary,
        "tips": tips[:3],
        "place": place,
    }


def _pose_copy(fill, portrait_frame, sharpness):
    if fill > 0.62:
        band = "close"
        headline = "Close crop"
    elif fill > 0.34:
        band = "medium"
        headline = "Comfortable distance"
    else:
        band = "wide"
        headline = "Wide scene"

    summary = (
        "This section reads the crop, not the body. "
        "It cannot see hands, eyes, or expression yet."
    )
    tips = []
    if band == "close":
        tips.append("In a tight crop, cut between joints on purpose. Avoid slicing through a wrist, ankle, or elbow.")
        tips.append("Ask for the chin slightly forward and down. That lengthens the neck when the camera is close.")
        tips.append("Leave a slim margin above the hair so the head does not touch the top edge.")
    elif band == "medium":
        tips.append("Angle the shoulders instead of standing square to the lens. One foot can step slightly forward.")
        tips.append("Give the hands a place: a pocket, a hip, a chair back, or a cup.")
        tips.append("Put the eyes near the upper third. That is the first place a viewer looks.")
    else:
        tips.append("The subject is small, so the pose has to read from a distance. Ask for a clear shape, like a walk or a lean.")
        tips.append("Turn the body toward the best light or the most interesting part of the background.")
        tips.append("A few steps closer, or a short telephoto around 50–85mm, will make the pose easier to see.")
    if portrait_frame and band != "wide":
        tips.append("Keep the camera near eye level unless you want a dramatic low or high angle.")
    if sharpness < 7:
        tips.append("The photo looks soft. Ask the person to pause, and press the shutter when they are still.")
    # The extra lines above are conditional. Keep the card short.
    unique = []
    for tip in tips:
        if tip not in unique:
            unique.append(tip)
    return {
        "headline": headline,
        "summary": summary,
        "tips": unique[:3],
        "band": band,
    }


def _camera_plan(brightness, warmth, band):
    if brightness < 75:
        scene = "Low light"
        aperture = "f/1.8 – f/2.8"
        shutter = "1/80 – 1/160 s"
        iso = "800 – 3200"
        reason = "The photo is dark, so the lens needs to stay wide and ISO may have to rise."
    elif brightness < 120:
        scene = "Indoor or open shade"
        aperture = "f/2.2 – f/4"
        shutter = "1/125 – 1/250 s"
        iso = "400 – 1600"
        reason = "There is some light, but not enough for a tiny aperture and a low ISO together."
    elif brightness < 185:
        scene = "Comfortable daylight"
        aperture = "f/2.8 – f/5.6"
        shutter = "1/250 – 1/500 s"
        iso = "100 – 400"
        reason = "Daylight gives you room to keep ISO low and still freeze a person."
    else:
        scene = "Strong sun"
        aperture = "f/5.6 – f/11"
        shutter = "1/500 – 1/2000 s"
        iso = "100 – 200"
        reason = "The scene is very bright. Close the aperture a little and watch white clothes and skies."

    if band == "close":
        focal = "50 – 85 mm"
    elif band == "medium":
        focal = "35 – 85 mm"
    else:
        focal = "24 – 50 mm"

    if warmth < -18:
        white_balance = "Cloudy or Shade"
    elif warmth > 22 and brightness < 130:
        white_balance = "Daylight or Tungsten"
    else:
        white_balance = "Daylight or Auto"

    return {
        "headline": scene,
        "summary": reason,
        "suggestions": [
            ("Aperture", aperture),
            ("Shutter", shutter),
            ("ISO", iso),
            ("Focal length", focal),
            ("White balance", white_balance),
        ],
        "tips": [
            "Shutter speed protects sharpness. For a standing person, try to stay at 1/125 s or faster.",
            "Raise ISO only after the aperture is as wide as you want. High ISO adds grain.",
            "Tap the screen on the face so focus and exposure are judged there, not on the background.",
        ],
    }


def _scores(brightness, contrast, shadow_pct, highlight_pct, sharpness, placement, near_edge):
    brightness_score = 100 - min(100, abs(brightness - 132) * 1.05)
    contrast_score = 100 - min(100, abs(contrast - 55) * 1.35)
    clip_penalty = min(45, shadow_pct * 0.7 + highlight_pct * 2.2)
    lighting = clamp(0.55 * brightness_score + 0.45 * contrast_score - clip_penalty)
    # A centered subject and a subject on a third are both sound. The edge is the problem.
    composition = clamp(100 - placement * 230 - (18 if near_edge else 0))
    detail = clamp(sharpness / 20 * 100)
    overall = clamp(0.42 * lighting + 0.33 * composition + 0.25 * detail)
    return lighting, composition, detail, overall


def _score_label(score):
    if score >= 85:
        return "Strong frame"
    if score >= 70:
        return "Solid photo"
    if score >= 55:
        return "Promising, with a few fixes"
    return "Useful practice shot"


def analyze_photo(image, exif=None, original_size=None):
    """
    Review one RGB photo.

    The result is a dictionary the webpage can draw. Keys:
    score, score_label, summary, metrics, lighting, composition, pose, camera.
    """
    rgb = flatten_to_rgb(image)
    width, height = original_size or rgb.size
    brightness, contrast, shadow_pct, highlight_pct = _tone_stats(rgb)
    red, _green, blue = _channel_means(rgb)
    warmth = red - blue
    sharpness = _sharpness(rgb)
    weight_x, weight_y = _visual_weight(rgb)
    fill = _crop_fill(rgb)
    third_distance = _nearest_third_distance(weight_x, weight_y)
    center_distance = ((weight_x - 0.5) ** 2 + (weight_y - 0.5) ** 2) ** 0.5
    placement = min(third_distance, center_distance + 0.05)
    near_edge = weight_x < 0.1 or weight_x > 0.9 or weight_y < 0.1 or weight_y > 0.9
    portrait_frame = height > width * 1.05

    lighting = _lighting_copy(brightness, contrast, shadow_pct, highlight_pct, warmth)
    composition = _composition_copy(width, height, weight_x, weight_y)
    pose = _pose_copy(fill, portrait_frame, sharpness)
    camera = _camera_plan(brightness, warmth, pose["band"])
    saved = read_saved_settings(exif)
    camera["saved"] = saved

    if saved.get("Shutter", "").startswith("1/"):
        try:
            shutter_bottom = int(saved["Shutter"].split("/")[1].split()[0])
        except ValueError:
            shutter_bottom = 999
        if shutter_bottom < 80 and sharpness < 10:
            camera["tips"] = [
                f"The file records {saved['Shutter']}, and fine detail is soft. Try 1/125 s or faster for people.",
                *camera["tips"],
            ][:3]

    _lighting_score, _composition_score, _detail_score, overall = _scores(
        brightness, contrast, shadow_pct, highlight_pct, sharpness, placement, near_edge
    )

    if sharpness < 8:
        sharp_label = "Soft"
    elif sharpness < 16:
        sharp_label = "Moderate"
    else:
        sharp_label = "Crisp"

    if warmth > 18:
        warmth_label = "Warm"
    elif warmth < -18:
        warmth_label = "Cool"
    else:
        warmth_label = "Neutral"

    summary = (
        f"{_score_label(overall)}. {pose['headline']} with {lighting['headline'].lower()} light, "
        f"and the brighter weight sits {composition['place']}."
    )

    return {
        "score": overall,
        "score_label": _score_label(overall),
        "summary": summary,
        "metrics": [
            ("Brightness", f"{brightness:.0f}"),
            ("Contrast", f"{contrast:.0f}"),
            ("Color", warmth_label),
            ("Detail", sharp_label),
        ],
        "lighting": lighting,
        "composition": composition,
        "pose": pose,
        "camera": camera,
        "size": (width, height),
    }


if __name__ == "__main__":
    # Run this file alone to see a review in the terminal:
    #   python photo_analysis.py
    sample = make_sample_portrait()
    report = analyze_photo(sample, original_size=sample.size)
    print(report["score_label"], report["score"])
    print(report["summary"])
    for name in ("lighting", "composition", "pose", "camera"):
        section = report[name]
        print()
        print(section["headline"])
        print(section["summary"])
        for tip in section["tips"]:
            print("-", tip)
