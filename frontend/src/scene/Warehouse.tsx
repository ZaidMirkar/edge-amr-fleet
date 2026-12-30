import { memo } from "react";
import type { Layout } from "../api";
import Building from "./Building";
import Lighting from "./Lighting";
import Racks from "./Racks";
import Stations from "./Stations";

/** Everything that never moves. Memoized: snapshots re-render the scene ten times a second. */
function Warehouse({ layout }: { layout: Layout }) {
  return (
    <group>
      <Lighting layout={layout} />
      <Building layout={layout} />
      <Racks layout={layout} />
      <Stations layout={layout} />
    </group>
  );
}

export default memo(Warehouse);
