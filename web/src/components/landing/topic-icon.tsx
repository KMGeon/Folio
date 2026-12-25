/** The terminal, calendar, book and pencil share the same grid as the acorns. */
const categories = [
  [
    ".aaaaaaaaaaaaaaaaaaaaa.",
    "aHHHHHHHHHHHHHHHHHHHHHa",
    "aHCCYYYGGGaaaaaaaaaaaaa",
    "aaaaaaaaaaaaaaaaaaaaaaa",
    "aKKKKKKKKKKKKKKKKKKKKKa",
    "aKKKKKKKKKKKKKKKKKKKKKa",
    "aKKKGGKKKKKKKKKKKKKKKKa",
    "aKKKKGGKKKKKKKKKKKKKKKa",
    "aKKKKKGGKKKKKKKKKKKKKKa",
    "aKKKKKKGGKKKKKKKKKKKKKa",
    "aKKKKKGGKKKKKKKKKKKKKKa",
    "aKKKKGGKKKKKKKKKKKKKKKa",
    "aKKKGGKKKKKHHHHHHKKKKKa",
    "aKKKKKKKKKKHHHHHHKKKKKa",
    "aKKKKKKKKKKKKKKKKKKKKKa",
    "abbbbbbbbbbbbbbbbbbbbba",
    ".bbbbbbbbbbbbbbbbbbbbb.",
  ],
  [
    "....aa........aa....",
    "....HH........HH....",
    ".CCCHHCCCCCCCCHHCCC.",
    "CLLLHHLLLLLLLLHHLLLC",
    "CLLLaaLLLLLLLLaaLLLC",
    "CCCCCCCCCCCCCCCCCCCC",
    "ssssssssssssssssssss",
    "YPPPPPPPPPPPPPPPPPPY",
    "YPPbbPPPbbPPPbbPPPPY",
    "YPPbbPPPbbPPPbbPPPPY",
    "YPPPPPPPPPPPPPPPPPPY",
    "YPPbbPPPPPPPLLLLPPPY",
    "YPPbbPPPbbPPLLCLPPPY",
    "YPPPPPPPbbPPLCLLPPPY",
    "YPPPPPPPPPPPLLLLPPPY",
    "YPPPPPPPPPPPPPPPPPPY",
    "YYYYYYYYYYYYYYYYYYYY",
    ".ssssssssssssssssss.",
  ],
  [
    "...PPPPPPP.....PPPPPPP...",
    ".PPPPPPPPPPY.YPPPPPPPPPP.",
    "aPPPPPPPPPPPYPPPPPPPPPPPa",
    "aPPssssssPPPYPPPssssssPPa",
    "aPPPPPPPPPPPYPPPPPPPPPPPa",
    "aPPssssssPPPYPPPssssssPPa",
    "aPPPPPPPPPPPYPPPPPPPPPPPa",
    "aPPssssPPPPPYPPPssssPPPPa",
    "aPPPPPPPPPPPYPPPPPPPPPPPa",
    "aPPPPPPPPPPPYPPPPPPPPPPPa",
    "aPPPPPPPPPPPYPPPPPPPPPPPa",
    "aYYYYYYPPPPPYPPPPPYYYYYYa",
    "aCCCCCCYYYYYsYYYYYCCCCCCa",
    "BBBBBBBCCCCCsCCCCCLLBBBBB",
    ".......BBBBBsBBBBBLL.....",
    "..................LL.....",
  ],
  [
    "................CCC..",
    "...............CLLLC.",
    "..............CPLLLLC",
    ".............CYPPLLLC",
    "............CYGYPPLC.",
    "...........CYOGGYPC..",
    "..........CYOOOGGC...",
    ".........CYOOOOGC....",
    "........CYOOOOGC.....",
    ".......CYOOOOGC......",
    "......CYOOOOGC.......",
    ".....CYOOOOGC........",
    "....CYOOOOGC.........",
    "...CYOOOOGC..........",
    "..CYOOOOGC...........",
    "..YPPPOGC............",
    ".YPPPPYC.............",
    ".aPPYYC..............",
    "aabYC................",
    "bbC..................",
  ],
];

const rgb: Record<string, string> = {
  K: "#0b292d",
  P: "#fbf5e2",
  H: "#d5ead1",
  G: "#b8f56e",
  Y: "#f8cf86",
  O: "#e9a045",
  C: "#f0825a",
  L: "#ba5036",
  s: "#aa6938",
  a: "#89b8a9",
  b: "#478078",
  B: "#436e88",
};

// Group adjacent pixels by colour so each icon needs only a few SVG paths.
const icons = categories.map((rows) => {
  const paths: Record<string, string> = {};
  rows.forEach((row, y) => {
    for (let x = 0; x < row.length; ) {
      const key = row[x],
        start = x;
      while (row[x] === key) x++;
      if (key !== ".") paths[key] = (paths[key] ?? "") + "M" + start + " " + y + "h" + (x - start) + "v1h-" + (x - start) + "Z";
    }
  });
  return { width: rows[0].length, height: rows.length, paths };
});

export function TopicIcon({ index }: { index: number }) {
  const { width, height, paths } = icons[index];
  return (
    <svg aria-hidden width={width * 2} height={height * 2} viewBox={`0 0 ${width} ${height}`} shapeRendering="crispEdges">
      {Object.entries(paths).map(([key, d]) => (
        <path key={key} fill={rgb[key]} d={d} />
      ))}
    </svg>
  );
}
