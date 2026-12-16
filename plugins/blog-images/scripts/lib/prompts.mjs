// Builds the generation prompt for each slot from the brand kit's style
// block, the slot's scene and the characters it uses. No text, letters or
// logos are ever requested: those are added by the compose step.

import { kitPath } from './kit.mjs';

export function buildPrompt(kit, slot) {
  const kindConfig = kit.slots[slot.kind];
  const styleKey = slot.style ?? kindConfig.style;
  const style = kit.styles[styleKey];
  const characters = (slot.characters ?? []).map((key) => kit.characters[key]);
  const cast = characters.map((c) => `[${c.name}: ${c.descriptor}]`).join(' and ');
  const subject = cast ? `${cast}. Scene: ${slot.scene}` : slot.scene;
  const framing = style.framing?.[slot.kind] ?? '';
  const size = slot.kind === 'featured' ? kindConfig.art_size : kindConfig.size;
  return {
    slot: slot.id,
    style: styleKey,
    size,
    prompt: [`${style.lead} ${subject}.`, framing, style.prompt].filter(Boolean).join(' '),
    negative: style.negative,
    refs: [
      ...characters.map((c) => kitPath(kit, c.ref)),
      ...(style.refs ?? []).map((ref) => kitPath(kit, ref)),
    ],
    save_as: `raw/${slot.id}-v1.png`,
  };
}

export function buildAllPrompts(kit, slots) {
  return slots.map((slot) => buildPrompt(kit, slot));
}

/** Copy-paste sheet for generating by hand in any image tool. */
export function promptsMarkdown(plan, prompts) {
  const sections = prompts.map((p) => [
    `## ${p.slot}  (${p.style}, ${p.size[0]}×${p.size[1]})`,
    '',
    '**Prompt**',
    '```',
    p.prompt,
    '```',
    '**Negative / avoid**',
    '```',
    p.negative,
    '```',
    p.refs.length ? `**Upload as references:**\n${p.refs.map((r) => `- ${r}`).join('\n')}` : '_No reference images._',
    '',
    `**Save the result as:** \`${p.save_as}\` (more variants: \`-v2\`, \`-v3\`…)`,
  ].join('\n'));
  return [`# Image prompts: ${plan.article.title}`, '', ...sections].join('\n\n');
}
