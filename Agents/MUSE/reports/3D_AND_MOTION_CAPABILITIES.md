# 3D and motion

**VERIFIED** for scene and timeline specifications. A scene contains ordered object nodes, parent references, proposed geometry, millimetre dimensions when provided, transforms, materials, texture digests, camera framing, relative light positions, an orbit proposal and reduced-motion behavior. Supplied components can be boxes, cylinders or planes with explicit dimensions. Validation rejects duplicate nodes and forward or invalid parents.

Front/rear roles come from the provided face map. For a simple image with matching background corners, local analysis estimates the apparent foreground bounds and aspect ratio. Frame dimensions, estimated silhouette ratios and physical dimensions are distinct fields. Side geometry, unseen artwork, actual material response and physical dimensions remain open when photographs cannot establish them. Texture sources are the exact original hashes.

## Offline geometry preview

**VERIFIED in Edge.** Export a dimensioned scene with `--export scene-html` to inspect the assembly. The viewer supports boxes, 24-sided elliptical cylinders, and two-sided planes. Reference proxies use a labeled bounding box. The exporter applies each node's rotations about X, Y and Z, then its translation, and composes the transforms with its ancestors. Positions and dimensions are in millimetres. The camera fits the full assembly and uses the scene's vertical field of view. Directional lighting and one matte color make it easier to inspect the form. Texture digests remain in the specification for a later artwork review.

The standalone file offers pointer rotation, keyboard rotation and tilt, direct front and rear views, and reset. A static SVG front elevation and the parts table work with scripting disabled or WebGL unavailable. An incomplete or over-budget assembly produces a table with the reason rendering was withheld. The viewer caps triangles at the lower of the scene's allocation and 2,048, limits the drawing buffer to 1,400 pixels per side and draws on demand. These local limits are separate from the proposed production scene budget.

The four-part dispenser sample rendered 300 triangles. Pixel comparisons verified pointer, keyboard and button rotation, exact reset, and distinct front/rear views under reduced motion. Context loss and restoration were exercised in a real WebGL context. The browser recorded zero external requests. Browser evidence covers this Edge installation. Texture mapping, mesh authoring, photogrammetry and production-device frame times remain unverified or unimplemented. [Interactive preview](../examples/dispenser-preview.html) · [Browser evidence](scene-browser.json)

Motion specifications contain target, trigger, delay, duration, property, easing, start/end keyframes, bounded offsets, loop policy, cancellation and a static equivalent. Presets include entrance, exit, hover/focus, scroll entry, product reveal and data-change transitions. The reactive core specifies eight event-based states. RMS, output activity and progress need authorized live signals. Verify event names with the host and suspend rendering when inactive.

Acceptance fixtures checked the two-view scene, missing physical dimensions and the eight-state core. The timeline, hierarchy and unsafe resource validation are covered by automated tests. Device profiling and actual runtime event binding are pending.
