"""Create an entirely synthetic Canvas Classic-style quiz ZIP."""
from pathlib import Path
import sys
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

NAMESPACE = "http://www.imsglobal.org/xsd/ims_qtiasiv1p2"


def example_item(section, ident, prompt, response_type="Single"):
    item = ET.SubElement(section, "item", ident=ident)
    presentation = ET.SubElement(item, "presentation")
    mat = ET.SubElement(presentation, "material")
    ET.SubElement(mat, "mattext", texttype="text/html").text = prompt
    lid = ET.SubElement(presentation, "response_lid", ident="answer",
                       rcardinality=response_type)
    choices = ET.SubElement(lid, "render_choice")
    for i, label in enumerate(("prime number", "even number", "square number"), 1):
        choice = ET.SubElement(choices, "response_label", ident=f"ans{i}")
        ET.SubElement(ET.SubElement(choice, "material"), "mattext").text = label
    processing = ET.SubElement(item, "resprocessing")
    rule = ET.SubElement(processing, "respcondition")
    cond = ET.SubElement(rule, "conditionvar")
    ET.SubElement(cond, "varequal", respident="answer").text = "ans1"
    ET.SubElement(rule, "setvar", varname="SCORE", action="Set").text = "100"
    feedback = ET.SubElement(item, "itemfeedback", ident="solution")
    ET.SubElement(ET.SubElement(feedback, "material"), "mattext").text = (
        '<img src="prime_number.svg" alt="prime number">')
    return item


def build(file_path):
    root = ET.Element("questestinterop", xmlns=NAMESPACE)
    section = ET.SubElement(ET.SubElement(root, "assessment", ident="demo"), "section")
    example_item(section, "figure-leak", '<p>What kind of number is shown?</p>'
                 '<figure><img src="../web_resources/prime_number.svg" '
                 'alt="The displayed value is a prime number.">'
                 '<figcaption>A prime-number example</figcaption></figure>')
    example_item(section, "missing-alt", '<p>What kind of number is shown?</p>'
                 '<img src="../web_resources/number.svg">')
    example_item(section, "no-warning", '<p>What kind of number is shown?</p>'
                 '<figure><img src="../web_resources/number.svg" alt="The number 7">'
                 '<figcaption>A number shown on a white square</figcaption></figure>')
    example_item(section, "decorative", '<img src="../web_resources/number.svg" '
                 'role="presentation" alt="">')
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" '
           'viewBox="0 0 100 100"><rect width="100" height="100" fill="white"/>'
           '<text x="50" y="68" text-anchor="middle" font-size="56">7</text></svg>')
    with ZipFile(file_path, "x", compression=ZIP_DEFLATED) as archive:
        archive.writestr("demo/demo.xml", ET.tostring(root, encoding="utf-8"))
        archive.writestr("web_resources/number.svg", svg)
        archive.writestr("web_resources/prime_number.svg", svg)


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("demo.zip"))
