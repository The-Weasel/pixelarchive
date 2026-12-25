'use strict';
// PixelArchive originals. All PNG artwork is bundled in static/pixel and served locally.
const HARDWARE_PHOTOS = [
  {
    "id": 18,
    "names": [
      "NES",
      "Nintendo Entertainment System"
    ],
    "url": "/pixel/nes.png"
  },
  {
    "id": 19,
    "names": [
      "SNES",
      "Super Nintendo",
      "Super Nintendo Entertainment System",
      "Super Nintendo Entertainment System (SNES)"
    ],
    "url": "/pixel/snes.png"
  },
  {
    "id": 4,
    "names": [
      "Nintendo 64",
      "N64",
      "Nintendo64"
    ],
    "url": "/pixel/n64.png"
  },
  {
    "id": 130,
    "names": [
      "Switch",
      "Nintendo Switch",
      "Nintendo Switch (2017)"
    ],
    "url": "/pixel/switch.png"
  },
  {
    "id": null,
    "names": [
      "Nintendo Switch 2",
      "Switch 2",
      "NS2"
    ],
    "url": "/pixel/switch-2.png"
  },
  {
    "id": null,
    "names": [
      "Nintendo Switch Lite",
      "Switch Lite"
    ],
    "url": "/pixel/switch-lite.png"
  },
  {
    "id": null,
    "names": [
      "Nintendo Switch OLED",
      "Nintendo Switch OLED Model",
      "Switch OLED"
    ],
    "url": "/pixel/switch-oled.png"
  },
  {
    "id": 33,
    "names": [
      "Game Boy",
      "Gameboy",
      "GB",
      "Nintendo Game Boy"
    ],
    "url": "/pixel/game-boy.png"
  },
  {
    "id": 22,
    "names": [
      "Game Boy Color",
      "Gameboy Color",
      "GBC",
      "Nintendo Game Boy Color"
    ],
    "url": "/pixel/game-boy-color.png"
  },
  {
    "id": 24,
    "names": [
      "Game Boy Advance",
      "Gameboy Advance",
      "GBA",
      "Nintendo Game Boy Advance"
    ],
    "url": "/pixel/game-boy-advance.png"
  },
  {
    "id": 21,
    "names": [
      "GameCube",
      "Nintendo GameCube",
      "NGC",
      "GC"
    ],
    "url": "/pixel/gamecube.png"
  },
  {
    "id": 20,
    "names": [
      "Nintendo DS",
      "NDS",
      "DS"
    ],
    "url": "/pixel/nintendo-ds.png"
  },
  {
    "id": 37,
    "names": [
      "Nintendo 3DS",
      "3DS"
    ],
    "url": "/pixel/nintendo-3ds.png"
  },
  {
    "id": 5,
    "names": [
      "Wii",
      "Nintendo Wii"
    ],
    "url": "/pixel/wii.png"
  },
  {
    "id": 41,
    "names": [
      "Wii U",
      "Nintendo Wii U",
      "WiiU"
    ],
    "url": "/pixel/wii-u.png"
  },
  {
    "id": 64,
    "names": [
      "Master System",
      "Sega Master System",
      "SMS"
    ],
    "url": "/pixel/master-system.png"
  },
  {
    "id": 29,
    "names": [
      "Mega Drive",
      "Sega Mega Drive",
      "Sega Genesis",
      "Genesis",
      "Sega Mega Drive/Genesis",
      "Mega Drive/Genesis"
    ],
    "url": "/pixel/mega-drive.png"
  },
  {
    "id": 35,
    "names": [
      "Game Gear",
      "Sega Game Gear",
      "GG"
    ],
    "url": "/pixel/game-gear.png"
  },
  {
    "id": 32,
    "names": [
      "Saturn",
      "Sega Saturn"
    ],
    "url": "/pixel/saturn.png"
  },
  {
    "id": 23,
    "names": [
      "Dreamcast",
      "Sega Dreamcast",
      "DC"
    ],
    "url": "/pixel/dreamcast.png"
  },
  {
    "id": 7,
    "names": [
      "PlayStation",
      "Sony PlayStation",
      "PlayStation 1",
      "PS1",
      "PSX"
    ],
    "url": "/pixel/playstation.png"
  },
  {
    "id": 8,
    "names": [
      "PlayStation 2",
      "Sony PlayStation 2",
      "PS2"
    ],
    "url": "/pixel/playstation-2.png"
  },
  {
    "id": 9,
    "names": [
      "PlayStation 3",
      "Sony PlayStation 3",
      "PS3"
    ],
    "url": "/pixel/playstation-3.png"
  },
  {
    "id": 48,
    "names": [
      "PlayStation 4",
      "Sony PlayStation 4",
      "PS4"
    ],
    "url": "/pixel/playstation-4.png"
  },
  {
    "id": 167,
    "names": [
      "PlayStation 5",
      "Sony PlayStation 5",
      "PS5"
    ],
    "url": "/pixel/playstation-5.png"
  },
  {
    "id": 38,
    "names": [
      "PSP",
      "PlayStation Portable",
      "Sony PSP"
    ],
    "url": "/pixel/psp.png"
  },
  {
    "id": 46,
    "names": [
      "PS Vita",
      "PlayStation Vita",
      "Sony PlayStation Vita",
      "PSVita"
    ],
    "url": "/pixel/ps-vita.png"
  },
  {
    "id": 11,
    "names": [
      "Xbox",
      "Microsoft Xbox",
      "Original Xbox"
    ],
    "url": "/pixel/xbox.png"
  },
  {
    "id": 12,
    "names": [
      "Xbox 360",
      "Microsoft Xbox 360",
      "X360"
    ],
    "url": "/pixel/xbox-360.png"
  },
  {
    "id": 49,
    "names": [
      "Xbox One",
      "Microsoft Xbox One",
      "XB1"
    ],
    "url": "/pixel/xbox-one.png"
  },
  {
    "id": 169,
    "names": [
      "Xbox Series",
      "Xbox Series X",
      "Xbox Series X|S",
      "Xbox Series X/S",
      "Microsoft Xbox Series X"
    ],
    "url": "/pixel/xbox-series.png"
  },
  {
    "id": 59,
    "names": [
      "Atari 2600",
      "Atari VCS"
    ],
    "url": "/pixel/atari-2600.png"
  },
  {
    "id": 80,
    "names": [
      "Neo Geo",
      "Neo Geo AES",
      "Neo-Geo AES",
      "SNK Neo Geo"
    ],
    "url": "/pixel/neo-geo.png"
  },
  {
    "id": 86,
    "names": [
      "PC Engine",
      "TurboGrafx-16",
      "TurboGrafx 16",
      "PC Engine/TurboGrafx-16"
    ],
    "url": "/pixel/pc-engine.png"
  },
  {
    "id": 15,
    "names": [
      "Commodore 64",
      "C64",
      "Commodore C64"
    ],
    "url": "/pixel/commodore-64.png"
  },
  {
    "id": 16,
    "names": [
      "Amiga",
      "Amiga 500",
      "Commodore Amiga"
    ],
    "url": "/pixel/amiga.png"
  },
  {
    "id": null,
    "names": [
      "Super Famicom",
      "Nintendo Super Famicom",
      "SFC"
    ],
    "url": "/pixel/super-famicom.png"
  }
];
const normalizeHardwareName = value => String(value || '').normalize('NFKC').toLowerCase().replace(/[^a-z0-9]+/g,'');
const hardwareNames = new Map(HARDWARE_PHOTOS.flatMap(p=>p.names.map(name=>[normalizeHardwareName(name),p])));
const hardwareIds = new Map(HARDWARE_PHOTOS.filter(p=>p.id).map(p=>[p.id,p]));
function hardwarePhoto(name, meta={}) {
  // Explicit variants (e.g. Switch 2 / OLED) win over a shared base platform ID.
  for(const candidate of [name,meta?.name,meta?.label,meta?.abbreviation]) {
    const found=hardwareNames.get(normalizeHardwareName(candidate));
    if(found) return found;
  }
  return hardwareIds.get(Number(meta?.id)) || null;
}
