export interface FeaturedItem {
  name: string;
  description: string;
  logo: string;
  url: string;
  tag: string;
  tagColor: string;
  category: string;
  ctaLabel: string;
  ctaUrl: string;
  websiteUrl: string;
  installCommand: string;
  metadata: Record<string, string>;
  links: Array<{ label: string; url: string }>;
}

export const FEATURED_ITEMS: FeaturedItem[] = [
  // 파트너 통합 항목을 여기에 추가하세요
  // 예시:
  // {
  //   name: 'BrightData',
  //   description: '...',
  //   logo: '/logos/brightdata.png',
  //   url: '/featured/brightdata',
  //   tag: 'Data',
  //   tagColor: 'blue',
  //   category: 'data',
  //   ctaLabel: '시작하기',
  //   ctaUrl: 'https://brightdata.com',
  //   websiteUrl: 'https://brightdata.com',
  //   installCommand: 'npx claude-code-templates@latest --agent brightdata',
  //   metadata: { Components: '5' },
  //   links: [],
  // },
];
