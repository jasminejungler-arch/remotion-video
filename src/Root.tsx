import { Composition, Folder } from "remotion";
import { MajapahitVoxShort } from "./MajapahitVox/MajapahitVoxShort";
import {
  MAJAPAHIT_FPS,
  MAJAPAHIT_HEIGHT,
  MAJAPAHIT_TOTAL_FRAMES,
  MAJAPAHIT_WIDTH,
} from "./MajapahitVox/timelineData";
import { ParisDiorama } from "./ParisDiorama";
import { RomeTimelapse } from "./RomeTimelapse/RomeTimelapse";
import {
  TOTAL_DURATION_FRAMES,
  VIDEO_FPS,
  VIDEO_HEIGHT,
  VIDEO_WIDTH,
} from "./RomeTimelapse/types";
import { HelloWorld } from "./HelloWorld";
import { Logo } from "./HelloWorld/Logo";
import { Title } from "./HelloWorld/Title";

// Each <Composition> is an entry in the sidebar!

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="MajapahitVoxShort"
        component={MajapahitVoxShort}
        durationInFrames={MAJAPAHIT_TOTAL_FRAMES}
        fps={MAJAPAHIT_FPS}
        width={MAJAPAHIT_WIDTH}
        height={MAJAPAHIT_HEIGHT}
      />
      <Composition
        id="RomeEternalEvolution"
        component={RomeTimelapse}
        durationInFrames={TOTAL_DURATION_FRAMES}
        fps={VIDEO_FPS}
        width={VIDEO_WIDTH}
        height={VIDEO_HEIGHT}
      />
      <Composition
        id="ParisPaperDiorama"
        component={ParisDiorama}
        durationInFrames={300}
        fps={30}
        width={1920}
        height={1080}
      />
      <Folder name="Elements">
        <Composition
          id="Logo"
          component={Logo}
          durationInFrames={150}
          fps={30}
          width={1920}
          height={1080}
          defaultProps={{
            logoColor1: "#91EAE4",
            logoColor2: "#86A8E7",
          }}
        />
        <Composition
          id="Title"
          component={Title}
          durationInFrames={115}
          fps={30}
          width={1920}
          height={1080}
          defaultProps={{
            titleText: "Welcome to Remotion",
            titleColor: "#000000",
          }}
        />
      </Folder>
      <Composition
        // You can take the "id" to render a video:
        // bunx remotion render HelloWorld
        id="HelloWorld"
        component={HelloWorld}
        durationInFrames={150}
        fps={30}
        width={1920}
        height={1080}
        // You can override these props for each render:
        // https://www.remotion.dev/docs/parametrized-rendering
        defaultProps={{
          titleText: "Welcome to Remotion",
          titleColor: "#000000",
        }}
      />

    </>
  );
};
