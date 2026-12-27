import "react";

declare module "react" {
  interface CSSProperties {
    "--strength"?: string;
  }
}
