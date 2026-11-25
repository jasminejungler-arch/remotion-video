export type TransitionStyle =
  | "paper-drop"
  | "paper-wipe-left"
  | "paper-wipe-right"
  | "paper-slide-up"
  | "paper-unfold";

export interface VoxSceneTiming {
  n: number;
  start: number;
  end: number;
  duration: number;
  editorialTitle: string;
  sentence: string;
  image: string;
  clipId: string;
  clipType: 1 | 2;
  positionInClip: 1 | 2;
  transition: TransitionStyle;
}

export const MAJAPAHIT_FPS = 30;
export const MAJAPAHIT_WIDTH = 1080;
export const MAJAPAHIT_HEIGHT = 1920;
export const MAJAPAHIT_LEAD_SEC = 0.1;
export const MAJAPAHIT_TOTAL_SEC = 59.93;
export const MAJAPAHIT_TOTAL_FRAMES = 1798;

export const MAJAPAHIT_SCENES: VoxSceneTiming[] = [
  {
    n: 1,
    start: 0.2,
    end: 5.49,
    duration: 5.29,
    editorialTitle: "MITOS KERUNTUHAN",
    sentence:
      "Bagaimana kalau kerajaan terbesar di Nusantara ternyata tidak hancur karena serangan musuh dari luar?",
    image: "majapahit/images/scene-001.png",
    clipId: "001",
    clipType: 1,
    positionInClip: 1,
    transition: "paper-drop",
  },
  {
    n: 2,
    start: 5.61,
    end: 10.25,
    duration: 4.64,
    editorialTitle: "SERANGAN MENDADAK",
    sentence:
      "Selama ini banyak orang mengira Majapahit tumbang dalam satu malam akibat serbuan kerajaan lain.",
    image: "majapahit/images/scene-002.png",
    clipId: "002",
    clipType: 2,
    positionInClip: 1,
    transition: "paper-drop",
  },
  {
    n: 3,
    start: 10.37,
    end: 15.94,
    duration: 5.57,
    editorialTitle: "PUNCAK KEJAYAAN",
    sentence:
      "Padahal, di puncak kejayaannya di abad keempat belas, pengaruh Majapahit membentang dari Sumatra hingga Papua.",
    image: "majapahit/images/scene-003.png",
    clipId: "002",
    clipType: 2,
    positionInClip: 2,
    transition: "paper-wipe-left",
  },
  {
    n: 4,
    start: 16.06,
    end: 19.54,
    duration: 3.48,
    editorialTitle: "PENGUASA LAUTAN",
    sentence:
      "Armada lautnya ditakuti, dan perdagangannya menguasai Asia Tenggara.",
    image: "majapahit/images/scene-004.png",
    clipId: "003",
    clipType: 2,
    positionInClip: 1,
    transition: "paper-drop",
  },
  {
    n: 5,
    start: 19.66,
    end: 25.14,
    duration: 5.48,
    editorialTitle: "RETAKNYA FONDASI",
    sentence:
      "Namun setelah Raja Hayam Wuruk wafat pada tahun 1389, fondasi raksasa itu mulai retak.",
    image: "majapahit/images/scene-005.png",
    clipId: "003",
    clipType: 2,
    positionInClip: 2,
    transition: "paper-slide-up",
  },
  {
    n: 6,
    start: 25.26,
    end: 28.96,
    duration: 3.7,
    editorialTitle: "PERANG PAREGREG",
    sentence:
      "Perebutan takhta memicu perang saudara berdarah yang dikenal sebagai Perang Paregreg.",
    image: "majapahit/images/scene-006.png",
    clipId: "004",
    clipType: 2,
    positionInClip: 1,
    transition: "paper-drop",
  },
  {
    n: 7,
    start: 29.08,
    end: 32.38,
    duration: 3.3,
    editorialTitle: "HANCUR DARI DALAM",
    sentence:
      "Selama bertahun-tahun, keluarga kerajaan saling menghancurkan kekuatan sendiri.",
    image: "majapahit/images/scene-007.png",
    clipId: "004",
    clipType: 2,
    positionInClip: 2,
    transition: "paper-unfold",
  },
  {
    n: 8,
    start: 32.5,
    end: 36.13,
    duration: 3.62,
    editorialTitle: "JALUR BERGESER",
    sentence:
      "Di saat yang sama, jalur perdagangan laut mulai bergeser ke Kesultanan Malaka.",
    image: "majapahit/images/scene-008.png",
    clipId: "005",
    clipType: 2,
    positionInClip: 1,
    transition: "paper-drop",
  },
  {
    n: 9,
    start: 36.25,
    end: 39.21,
    duration: 2.96,
    editorialTitle: "PESISIR MEMISAH",
    sentence:
      "Pelabuhan-pelabuhan pesisir yang dulu setia perlahan melepaskan diri.",
    image: "majapahit/images/scene-009.png",
    clipId: "005",
    clipType: 2,
    positionInClip: 2,
    transition: "paper-wipe-right",
  },
  {
    n: 10,
    start: 39.33,
    end: 43.3,
    duration: 3.96,
    editorialTitle: "BUKAN SATU PERANG",
    sentence:
      "Kejutan terbesarnya, Majapahit tidak pernah benar-benar kalah dalam satu pertempuran besar.",
    image: "majapahit/images/scene-010.png",
    clipId: "006",
    clipType: 2,
    positionInClip: 1,
    transition: "paper-drop",
  },
  {
    n: 11,
    start: 43.42,
    end: 49.31,
    duration: 5.89,
    editorialTitle: "KAS KOSONG",
    sentence:
      "Kerajaannya lebih dulu kehabisan napas karena kas kosong, konflik keluarga, dan wilayah yang tercerai-berai dari dalam.",
    image: "majapahit/images/scene-011.png",
    clipId: "006",
    clipType: 2,
    positionInClip: 2,
    transition: "paper-slide-up",
  },
  {
    n: 12,
    start: 49.43,
    end: 53.75,
    duration: 4.32,
    editorialTitle: "POLA SEJARAH",
    sentence:
      "Pola ini terus berulang dalam sejarah, bahkan pada perusahaan dan negara modern hari ini.",
    image: "majapahit/images/scene-012.png",
    clipId: "007",
    clipType: 2,
    positionInClip: 1,
    transition: "paper-drop",
  },
  {
    n: 13,
    start: 53.87,
    end: 59.41,
    duration: 5.54,
    editorialTitle: "RETAK DARI DALAM",
    sentence:
      "Imperium terbesar jarang runtuh oleh pukulan dari luar—mereka hampir selalu roboh oleh retakan dari dalam.",
    image: "majapahit/images/scene-013.png",
    clipId: "007",
    clipType: 2,
    positionInClip: 2,
    transition: "paper-wipe-left",
  },
];
