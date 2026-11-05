---
name: character-asset-prompt-builder
description: Transform a character photo, one or more visual references, a text-only character description, or an existing asset sheet into a polished image-generation prompt for a configurable three-panel character asset reference sheet. Use when the user asks for 人物资产提示词, 角色资产图, 人物正反面与脸部特写, 三栏人物设定图, character asset sheet, character reference sheet, or wants to optimize or edit an existing character prompt into this structure.
---

# Character Asset Prompt Builder

> 序幕收录本文与 `master-template.md`，供用户要人物设定图时使用（海报、插画、其他镜头参考）。在序幕里写完提示词就直接出图（`image_cloud.py`），不停下来等用户确认；版式用默认三栏：背面全身、正面全身（不露头）、头肩特写，16:9。生成的脸会偏离本人，**不作为数字人视频的开场画面或长相参考**，原因见 [数字人](../avatar.md#人物从真照片出发只重画一次)。其余规则照下文。

Generate a production-ready prompt for a single-canvas, three-panel character asset sheet. Optimize the prompt only; do not generate an image unless the user explicitly asks for image generation.

## Read the template

Read [master-template.md](master-template.md) completely before composing every deliverable. Select the appropriate opening block for image input, text input, or editing an existing asset sheet.

## Determine the input mode

### Character image

- Treat the attached image as the identity source.
- Describe only visible, production-relevant traits: apparent age range, face shape, skin tone, hair, facial hair, distinctive non-sensitive features, body build, expression and visible accessories.
- Do not identify the person or infer ethnicity, nationality, religion, health, personality or other sensitive facts.
- Use the phrase `the person in the attached reference image` in the final English prompt.
- Preserve identity unless the user explicitly requests a facial change.

### Text-only character description

- Use the supplied description as the source of truth.
- Convert loose prose into concrete visual attributes without changing the character concept.
- Fill harmless production gaps with the defaults below; do not ask questions when a coherent default is sufficient.
- Do not mention an attached reference image when none exists.

### Image plus text

- Let the image control facial identity, visible body traits and immutable natural features.
- Let the text control role, wardrobe, styling, props, requested transformations and art direction.
- Apply an explicit requested change even when it differs from the image; preserve everything else.

### Existing three-panel asset sheet

- Use edit mode.
- Separate the request into `LOCKED ELEMENTS` and `CHANGE ONLY`.
- Lock layout, panel order, camera, proportions, identity, background and lighting unless the user explicitly changes them.
- Describe unchanged elements briefly instead of rebuilding them unnecessarily.

## Build the character specification

Extract or resolve these fields before writing:

1. Identity lock and permitted facial changes.
2. Apparent age presentation, gender presentation, height impression, build and proportions.
3. Role, era, cultural or genre direction and mood.
4. Upper garment, lower garment, footwear and every visible layer.
5. Material, color, cut, closure, seams, wear state and construction details.
6. Hair, facial hair, eyewear, headwear, jewelry and other accessories.
7. Props, weapons, tools, bags, shields or equipment.
8. Branding mode: unbranded by default; fictional branding only when requested.
9. Panel order and head treatment.
10. Background, lighting, framing, realism level and aspect ratio.

Resolve contradictions by prioritizing, in order: the user's latest explicit instruction, their text brief, then visible reference details, then skill defaults. State a short assumption only when it materially affects the result.

## Apply stable defaults

Use these defaults when the user does not specify otherwise:

- Layout: left rear full-body view, center front full-body view, right head-and-shoulders portrait.
- Full-body presentation: headless ghost-mannequin style with no head visible above the collar.
- Complex headgear: retain the headgear but keep the facial opening naturally empty; never place a blurred rectangle or flat patch over a face.
- Pose: upright neutral asset-display stance, arms relaxed, feet fully visible.
- Branding: completely unbranded, with no logos or readable text.
- Background: clean neutral dark-grey seamless studio.
- Lighting: soft even softbox lighting, neutral color balance, soft contrast and subtle contact shadow.
- Camera: straight-on, eye-level, orthographic-style asset photography with minimal perspective distortion.
- Rendering: photorealistic, natural skin and material texture, 8K detail, 16:9.

Allow the user to override any default. For stylized or historical characters, preserve their requested body type and equipment rather than forcing a fashion-model silhouette.

## Enforce panel logic

- Keep the same physical outfit, body proportions, materials, colors and scale across all panels.
- Make the front and rear views mechanically compatible: seams, straps, belts, armor connections, hems, closures and props must correspond.
- Show the complete body and footwear in both full-body panels without cropping or overlap.
- Reserve the only clearly visible face for the portrait panel unless the user asks for another treatment.
- Keep portrait headwear, hair and important accessories inside the frame.
- Use thin divider lines and balanced panel spacing when appropriate.
- Prevent the portrait from consuming so much width that the full-body panels become cramped.

## Control identity edits

- Phrase facial modifications as an explicit delta: change only the requested feature and keep all other anatomy identical.
- Specify both the desired state and exclusions. Example: `retain a neat thin mustache; chin and jaw clean-shaven; no goatee and no beard`.
- Never silently add beauty retouching, age changes, body slimming, facial reshaping or skin smoothing.
- Use `faithfully match` rather than promising technically impossible pixel identity when no direct editing workflow is available.

## Handle branding and IP

- Default to no branding, no text and no logos.
- When fictional branding is requested, invent names and explicitly forbid real brands, teams, sponsors and existing logos.
- If the user supplies real branding but also requests NON-IP output, replace it with a clearly fictional equivalent and mention the substitution briefly.

## Compose the deliverable

Return, in this order:

1. `角色资产设定摘要` — 3–6 concise Chinese bullets covering identity, outfit and layout. Omit when the user asks for prompt only.
2. `优化后的英文提示词` — one copy-ready prompt in a fenced text block.
3. `可选调整项` — at most three useful variables only when meaningful.

Write the final prompt in English by default because it is intended for image-generation models. Produce Chinese or bilingual output when requested.

Do not leave square-bracket placeholders, alternatives, instructional notes or template labels inside the final copy-ready prompt. Convert every field into a concrete decision. Integrate negative constraints into the end of the prompt instead of producing an unrelated generic negative prompt.

## Quality gate

Before responding, verify all of the following:

- The identity source is unambiguous.
- All explicit facial changes are isolated and all other identity traits are locked.
- Panel count, order, view direction and head treatment are explicit.
- The same outfit is described across front, rear and portrait views.
- Full-body panels include legs and footwear without cropping.
- Materials, colors, accessories and props are concrete.
- Branding rules match the user's intent.
- Background, lighting, camera and aspect ratio are specified.
- The avoidance block covers extra panels, overlap, anatomy errors, face blocks, inconsistent wardrobe, cropped feet, text and watermarks.
- No unresolved placeholders remain.

