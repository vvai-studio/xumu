# Master prompt template

Use this reference as a composition framework. Replace every placeholder and remove every unused conditional block before delivering the prompt.

## Contents

- Opening block: attached character image
- Opening block: text-only character
- Opening block: edit an existing asset sheet
- Shared character and wardrobe body
- Branding blocks
- Three-panel layout
- Consistency, studio and camera block
- Composition rules

## Opening block: attached character image

```text
Create a professional three-panel character asset reference sheet on one seamless 16:9 canvas, based on the person in the attached reference image.

IDENTITY LOCK:
Faithfully match the person's recognizable facial identity from the reference image: [VISIBLE IMMUTABLE FACIAL FEATURES]. Preserve the same apparent age, facial proportions, skin tone, hairstyle, hairline and distinctive natural features.

Change only [REQUESTED FACIAL DELTA]. Keep every other facial characteristic unchanged. The character has [EXPRESSION] and looks [GAZE].
```

When no facial change is requested, replace the second paragraph with:

```text
Do not alter the facial anatomy, apparent age, skin tone, hairstyle or distinctive identity traits. The character has [EXPRESSION] and looks [GAZE].
```

## Opening block: text-only character

```text
Create a professional three-panel character asset reference sheet on one seamless 16:9 canvas.

CHARACTER IDENTITY:
[APPARENT AGE AND GENDER PRESENTATION]. [FACE SHAPE, SKIN TONE, EYES, EYEBROWS, NOSE, LIPS, HAIRLINE, HAIRSTYLE, FACIAL HAIR AND DISTINCTIVE VISIBLE FEATURES]. The character has [EXPRESSION] and looks [GAZE]. Keep this exact identity consistent throughout the sheet.
```

## Opening block: edit an existing asset sheet

```text
Edit the attached three-panel character asset reference sheet.

LOCKED ELEMENTS:
Keep the exact same [CANVAS RATIO, THREE-PANEL STRUCTURE, PANEL ORDER, DIVIDERS, BACKGROUND, LIGHTING, CAMERA, FRAMING, PROPORTIONS AND IDENTITY AS APPLICABLE].

CHANGE ONLY:
[EXPLICIT DELTA LIST].

Everything not listed must remain unchanged. Apply every wardrobe change consistently to all applicable views.
```

## Shared character and wardrobe body

```text
BODY:
[APPARENT AGE PRESENTATION], [GENDER PRESENTATION], [HEIGHT IMPRESSION], [BUILD], [SHOULDER WIDTH] and [BODY PROPORTIONS]. Preserve this body type consistently in both full-body panels. Do not beautify, slim, exaggerate or standardize the body unless explicitly requested.

CHARACTER ROLE AND VISUAL CONCEPT:
Reimagine the character as [ROLE, OCCUPATION OR FICTIONAL/HISTORICAL IDENTITY]. Overall visual direction: [ERA, CULTURAL OR GENRE INFLUENCE, STYLE AND MOOD].

OUTFIT:
The character wears one completely consistent outfit across all three panels.

Upper body: [GARMENT, COLOR, MATERIAL, COLLAR, FASTENING, CUT, LAYERS, SEAMS AND CONSTRUCTION].

Lower body: [GARMENT, COLOR, MATERIAL, WAIST, CUT, LENGTH AND CONSTRUCTION].

Footwear: [TYPE, COLOR, MATERIAL, FASTENING AND SOLE].

Outerwear, armor or equipment: [ITEMS, MATERIALS, CONNECTIONS, STRAPS, BELTS AND PLACEMENT].

Accessories and headwear: [HAIR ACCESSORIES, GLASSES, HAT, HELMET, JEWELRY, GLOVES, WATCH OR NONE].

Props: [WEAPONS, SHIELD, BAG, TOOL OR NONE], with believable scale and grip.

Surface condition: [CLEAN, WORN, WEATHERED, DISTRESSED OR BATTLE-WORN], showing [SPECIFIC MATERIAL TEXTURE AND AGEING].

Every garment, armor piece, accessory and prop must remain identical in design, color, material, scale and placement across every applicable panel. Do not redesign the outfit between views.
```

## Branding block: unbranded default

```text
BRANDING:
Everything is completely unbranded: no logos, no lettering, no labels, no readable text, no watermarks and no decorative marks resembling existing brands.
```

## Branding block: fictional branding

```text
FICTIONAL BRANDING ONLY:
Use only original invented names and original fictional graphic marks: [FICTIONAL NAMES, NUMBERS AND PLACEMENT]. No real brands, teams, organizations, sponsors or existing logos.
```

## Three-panel layout

The default order is rear, front, portrait. Reverse the first two panels only when the user requests it or when an existing sheet already establishes another order.

```text
PANEL LAYOUT:
Three clearly separated vertical panels on one continuous canvas, with balanced spacing, no overlap and thin understated divider lines.

LEFT — FULL-BODY REAR VIEW:
A complete rear view of the exact outfit, standing upright in a neutral asset-display pose, arms relaxed. Show the back construction, rear seams, straps, belt, garment hem, trouser cut and footwear heels. Both feet are fully visible on the floor.

Head treatment: [HEADLESS GHOST MANNEQUIN / REQUIRED HEADGEAR RETAINED WITH THE FACIAL OPENING NATURALLY EMPTY]. Do not show a second face and do not cover the head area with a blurred rectangle or flat patch.

CENTER — FULL-BODY FRONT VIEW:
A complete front view of the exact same outfit and body proportions, arms relaxed at the sides. Show the collar, opening, chest construction, layers, waist treatment, lower garment and footwear. Both feet are fully visible on the floor.

Use the same head treatment as the rear panel.

RIGHT — PORTRAIT:
A tight high-resolution head-and-shoulders portrait, looking [GAZE]. Show [HAIR, FACIAL HAIR, HEADWEAR, EYEWEAR, JEWELRY AND FACE-LEVEL DETAILS]. The collar and upper edge of the same outfit are visible at the shoulders. Keep all important hair and headwear inside the frame. The portrait must remain the same person and must not overpower or crowd the two full-body panels.
```

If the requested order is front, rear, portrait, swap the left and center headings and their descriptions without changing anything else.

## Consistency, studio and camera block

```text
CONSISTENCY:
Maintain the exact same character identity, body type, outfit construction, materials, colors, accessories and lighting across all three panels. The front and rear views must represent the same physical garment. Keep seams, closures, straps, armor connections, fabric behavior and prop scale mechanically compatible.

STUDIO PRESENTATION:
[BACKGROUND COLOR] seamless studio background, [LIGHTING], neutral color balance, soft controlled contrast and realistic contact shadows beneath the feet. No environmental scenery or distracting set elements.

CAMERA AND FRAMING:
Straight-on orthographic-style asset photography, neutral eye-level camera and minimal perspective distortion. Show the entire outfit and footwear in both full-body panels without cropping. Keep all figures inside their assigned panels.

[PHOTOREALISTIC OR REQUESTED STYLE], high-detail material rendering, natural skin texture, realistic fabric and metal response, organic color, 8K detail, NON-IP, 16:9.

AVOID:
extra panels, duplicated characters, overlapping figures, cropped feet, cropped headwear, distorted anatomy, extra limbs, mismatched front and rear outfits, inconsistent colors, changed body shape, changed facial identity, multiple visible faces, blurred facial features, blank rectangular face blocks, floating clothing parts, broken armor connections, deformed hands, duplicated props, accidental readable text, real-world logos, watermarks and signatures.
```

## Composition rules

- Convert the framework into natural, specific English; do not dump unresolved labels into the result.
- Repeat identity constraints near the portrait block when facial fidelity is the primary requirement.
- Repeat outfit consistency near the panel block when the wardrobe is complex.
- For a simple casual outfit, keep material and construction language concise.
- For armor, uniforms or technical clothing, specify connection logic, front/rear correspondence and wear state.
- For a prop used only in one view, state exactly which panel contains it and keep the other hand positions explicit.
- If the source image already contains branded clothing but the target is NON-IP, replace branding with blank fabric or fictional marks according to the selected branding mode.
