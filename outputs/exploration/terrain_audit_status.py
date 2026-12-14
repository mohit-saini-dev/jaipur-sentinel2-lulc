def get_assessment_status(target_count, ring_count):
    """Classify whether target and surrounding-ring statistics are available."""
    if target_count == 0:
        return "no_valid_target_pixels"
    if ring_count == 0:
        return "no_valid_ring_pixels"
    return "assessed"
