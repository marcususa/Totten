TEXT_BACKGROUND_PAIRS = {
    "text_primary": (
        "bg_panel", "bg_surface", "bg_elevated", "bg_recessed",
        "btn_initial", "btn_hover", "btn_active", "btn_disabled",
        "pill_bg", "pill_hover",
    ),
    "text_secondary": ("bg_panel", "bg_surface", "bg_elevated", "bg_recessed"),
    "status_text": ("bg_panel", "bg_surface", "bg_elevated", "bg_recessed"),
    "eval_red": ("bg_panel", "bg_surface", "bg_elevated", "bg_recessed"),
    "eval_orange": ("bg_panel", "bg_surface", "bg_elevated", "bg_recessed"),
    "eval_green": ("bg_panel", "bg_surface", "bg_elevated", "bg_recessed"),
    "eval_light_blue": ("bg_panel", "bg_surface", "bg_elevated", "bg_recessed"),
    "eval_default": ("bg_panel", "bg_surface", "bg_elevated", "bg_recessed"),
    "active_tracker_fg": ("active_tracker_bg",),
}
MINIMUM_TEXT_CONTRAST = 4.5


def _parse_hex_color(color):
    if not isinstance(color, str):
        return None
    value = color.strip().lstrip("#")
    if len(value) == 3:
        value = "".join(character * 2 for character in value)
    if len(value) != 6:
        return None
    try:
        return tuple(int(value[index:index + 2], 16) for index in (0, 2, 4))
    except ValueError:
        return None


def _relative_luminance(color):
    rgb = _parse_hex_color(color)
    if rgb is None:
        return None

    channels = []
    for channel in rgb:
        normalized = channel / 255
        channels.append(
            normalized / 12.92
            if normalized <= 0.04045
            else ((normalized + 0.055) / 1.055) ** 2.4
        )
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(foreground, background):
    foreground_luminance = _relative_luminance(foreground)
    background_luminance = _relative_luminance(background)
    if foreground_luminance is None or background_luminance is None:
        return 0.0
    lighter = max(foreground_luminance, background_luminance)
    darker = min(foreground_luminance, background_luminance)
    return (lighter + 0.05) / (darker + 0.05)


def _blend_hex_color(color, target, amount):
    source_rgb = _parse_hex_color(color)
    target_rgb = _parse_hex_color(target)
    blended = tuple(
        round(source + (end - source) * amount)
        for source, end in zip(source_rgb, target_rgb)
    )
    return "#" + "".join(f"{channel:02x}" for channel in blended)


def _minimum_contrast(foreground, backgrounds):
    return min(contrast_ratio(foreground, background) for background in backgrounds)


def _adjust_foreground(
    foreground, backgrounds, minimum_contrast=MINIMUM_TEXT_CONTRAST
):
    if _minimum_contrast(foreground, backgrounds) >= minimum_contrast:
        return foreground

    adjusted_options = []
    for target in ("#111827", "#f9fafb"):
        if _minimum_contrast(target, backgrounds) < minimum_contrast:
            continue

        low, high = 0.0, 1.0
        for _ in range(24):
            midpoint = (low + high) / 2
            candidate = _blend_hex_color(foreground, target, midpoint)
            if _minimum_contrast(candidate, backgrounds) >= minimum_contrast:
                high = midpoint
            else:
                low = midpoint
        candidate = _blend_hex_color(foreground, target, high)
        source_rgb = _parse_hex_color(foreground)
        candidate_rgb = _parse_hex_color(candidate)
        distance = sum((source - adjusted) ** 2 for source, adjusted in zip(source_rgb, candidate_rgb))
        adjusted_options.append((distance, candidate))

    if adjusted_options:
        return min(adjusted_options)[1]

    best_candidate = foreground
    best_contrast = _minimum_contrast(foreground, backgrounds)
    best_distance = 0
    source_rgb = _parse_hex_color(foreground)
    for target in ("#111827", "#f9fafb"):
        for step in range(1, 101):
            candidate = _blend_hex_color(foreground, target, step / 100)
            candidate_contrast = _minimum_contrast(candidate, backgrounds)
            candidate_rgb = _parse_hex_color(candidate)
            distance = sum(
                (source - adjusted) ** 2
                for source, adjusted in zip(source_rgb, candidate_rgb)
            )
            if candidate_contrast > best_contrast or (
                candidate_contrast == best_contrast and distance < best_distance
            ):
                best_candidate = candidate
                best_contrast = candidate_contrast
                best_distance = distance
    return best_candidate


def ensure_foreground_contrast(foreground, backgrounds):
    """Returns a foreground color adjusted for the supplied backgrounds."""
    if _parse_hex_color(foreground) is None:
        return foreground

    valid_backgrounds = [
        background for background in backgrounds
        if _parse_hex_color(background) is not None
    ]
    if not valid_backgrounds:
        return foreground

    return _adjust_foreground(foreground, valid_backgrounds)


def darken_medium_border_ring(theme, tier):
    """Returns a Medium-tier theme copy with its ring blended toward its panel."""
    adjusted_theme = dict(theme)
    if str(tier).strip().lower() != "medium":
        return adjusted_theme

    ring = adjusted_theme.get("border_ring")
    panel = adjusted_theme.get("bg_panel")
    if (
        _parse_hex_color(ring) is None
        or _parse_hex_color(panel) is None
        or _relative_luminance(panel) >= _relative_luminance(ring)
    ):
        return adjusted_theme

    adjusted_theme["border_ring"] = _blend_hex_color(ring, panel, 0.4)
    return adjusted_theme


def ensure_theme_contrast(theme):
    """Returns a theme copy with readable foregrounds for known text/background pairs."""
    adjusted_theme = dict(theme)
    for foreground_key, background_keys in TEXT_BACKGROUND_PAIRS.items():
        foreground = adjusted_theme.get(foreground_key)
        if _parse_hex_color(foreground) is None:
            continue
        backgrounds = [
            adjusted_theme[key]
            for key in background_keys
            if _parse_hex_color(adjusted_theme.get(key)) is not None
        ]
        if backgrounds:
            adjusted_theme[foreground_key] = _adjust_foreground(foreground, backgrounds)
    return adjusted_theme