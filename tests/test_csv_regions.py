from ui import load_demo_regions


def test_load_demo_regions_parses_rsna_float_coordinates():
    csv_bytes = (
        "patientId,x,y,width,height,Target\n"
        "00436515-870c-4b36-a041-de91049b9ab4,264.0,152.0,213.0,379.0,1\n"
        "00436515-870c-4b36-a041-de91049b9ab4,562.5,152.2,256.0,453.0,1\n"
        "0004cfab-14fd-4e49-80ba-63a80b6bddd6,,,,,0\n"
        "bad-row,nan,10.0,20.0,30.0,1\n"
    ).encode("utf-8")

    regions = load_demo_regions(csv_bytes)
    pid = "00436515-870c-4b36-a041-de91049b9ab4"
    assert pid in regions
    assert regions[pid] == [
        {"x": 264, "y": 152, "width": 213, "height": 379},
        {"x": 562, "y": 152, "width": 256, "height": 453},
    ]
    assert "0004cfab-14fd-4e49-80ba-63a80b6bddd6" not in regions
    assert "bad-row" not in regions
