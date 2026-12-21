import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Rebuilt",
    short_name: "Rebuilt",
    description: "Vehicle damage inspection",
    id: "/",
    start_url: "/dashboard",
    shortcuts: [{ name: "Vehicles", url: "/vehicles" }],
    display: "standalone",
    background_color: "#f5f1ea",
    theme_color: "#f5f1ea",
    icons: [192, 512].map((s) => ({ src: `/icon-${s}.png`, sizes: `${s}x${s}`, type: "image/png" })),
  };
}
