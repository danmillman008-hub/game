# کوچه‌ی خیال / Ink & Sprite Village

An interactive 2D scene combining the SVG village and animation engine from [line-art-animation](https://github.com/JDhruv14/line-art-animation) with an animated character from [agent-sprite-forge](https://github.com/0x0funky/agent-sprite-forge). The character traverses the foreground while the village runs its own day/night cycle, weather and interactions. This is a composed browser animation, not an AI sprite-generation pipeline or a rendered video.

## Run

Requires Node.js 20.19+ or 22.12+.

```sh
npm install
npm run dev
```

Use the time buttons, drag the sun or moon, or interact with the villagers, animals, water and buildings. `npm run build` builds the production site. The scene respects the operating system's reduced-motion setting.

## Credits

The village code and libraries in `examples/village` and `lib` are adapted from line-art-animation (JDhruv14); `public/assets/wanderer.gif` is from agent-sprite-forge (0x0funky). Both are MIT licensed; see `licenses/` for the original notices.
