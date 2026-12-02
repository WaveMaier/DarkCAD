// occt-import-js (OpenCascade as WebAssembly) ships no types. These are the parts used here.
declare module "occt-import-js" {
  export interface OcctMesh {
    attributes: { position: { array: number[] }; normal?: { array: number[] } };
    index?: { array: number[] };
    color?: [number, number, number];
  }
  export interface OcctResult {
    success: boolean;
    meshes: OcctMesh[];
  }
  export interface Occt {
    ReadStepFile(content: Uint8Array, params: null): OcctResult;
  }
  export default function occtimportjs(options?: { locateFile?: (file: string) => string }): Promise<Occt>;
}
