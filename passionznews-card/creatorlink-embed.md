# PassionzNews 3D 카드 — CreatorLink 임베드 코드

- 카드 페이지: <https://hank3149.github.io/3d-store-grid/passionznews-card/>
- 클릭 시 `https://news.thepassionz.com` 새 탭으로 이동 (`target="_blank" rel="noopener noreferrer"`)
- iframe 배경 투명(`body { background: transparent }`) · 외부 폰트/CDN/스크립트 0개
- 카드 비율: iframe 너비 760px 미만은 **16:10**, 760px 이상은 **16:9** (아래 CSS가 iframe 높이를 같은 비율로 맞춰 자동으로 맞습니다)
- 카드가 스스로 높이를 부모 창에 알려줍니다: `{ type: 'passionznews-card:height', height }` / 다시 요청하려면 iframe에 `{ type: 'passionznews-card:request-height' }` 전송 (store-grid와 같은 방식)

CreatorLink 편집 화면에서는 **HTML은 HTML 입력칸, CSS는 CSS 입력칸**에 나눠 붙여 넣습니다.
(HTML 안에 `<style>`을 같이 넣어도 동작하지만, 편집기가 분리되어 있으면 아래 CSS 칸을 쓰는 편이 깔끔합니다.)

---

## 1) `/ARTICLES` 상단 — 「Articles / 언론 보도」 제목 아래, Brand News & Case News 위

### HTML

```html
<div class="pznx-embed pznx-embed-articles">
  <iframe
    class="pznx-frame"
    src="https://hank3149.github.io/3d-store-grid/passionznews-card/"
    title="PassionzNews"
    loading="lazy"></iframe>
</div>
```

### CSS

```css
.pznx-embed {
  width: 100%;
  max-width: 960px;
  margin: 0 auto 30px;
  padding: 0 12px;
  box-sizing: border-box;
  background: transparent;
}

.pznx-frame {
  display: block;
  width: 100%;
  height: auto;
  aspect-ratio: 16 / 10;
  border: 0;
  background: transparent;
  color-scheme: dark;
}

@media (min-width: 760px) {
  .pznx-frame { aspect-ratio: 16 / 9; }
}
```

배치 팁: `/ARTICLES`에서 `Brand News & Case News` 섹션 제목 바로 위 또는 기존 첫 카드(브랜드뉴스) 위에 이 블록을 두면, 같은 블랙·은빛 빛결 계열이라 기존 카드와 자연스럽게 이어집니다. 좌우 여백은 `.pznx-embed`의 `padding: 0 12px`(모바일은 목록 여백에 맞춰 조절)로 기존 카드와 정렬을 맞춥니다.

---

## 2) `/BUSINESS` — PromptBase 카드 **우측** 배치 (데스크톱 2열 / 모바일 1열)

### HTML

```html
<div class="pznx-row">
  <div class="pznx-main">
    <!-- 여기에 기존 PromptBase 카드 코드(이미지·링크 또는 iframe)를 그대로 둡니다 -->
  </div>
  <div class="pznx-side">
    <iframe
      class="pznx-frame"
      src="https://hank3149.github.io/3d-store-grid/passionznews-card/"
      title="PassionzNews"
      loading="lazy"></iframe>
  </div>
</div>
```

### CSS

```css
.pznx-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 18px;
  width: 100%;
  max-width: 1040px;
  margin: 0 auto 30px;
  padding: 0 12px;
  box-sizing: border-box;
  align-items: center;
  background: transparent;
}

.pznx-main,
.pznx-side {
  min-width: 0;
}

.pznx-frame {
  display: block;
  width: 100%;
  height: auto;
  aspect-ratio: 16 / 10;
  border: 0;
  background: transparent;
  color-scheme: dark;
}

@media (min-width: 760px) {
  .pznx-row {
    grid-template-columns: minmax(0, 1.3fr) minmax(0, 1fr);
    gap: 20px;
  }
}
```

배치 팁
- 데스크톱(760px 이상)에서는 PromptBase가 왼쪽, PassionzNews 카드가 오른쪽(16:10)에 나란히 놓입니다. 모바일에서는 PromptBase 아래로 내려갑니다.
- 두 카드 높이를 더 맞추고 싶으면 `.pznx-row { align-items: stretch; }`로 바꾸고 `.pznx-side .pznx-frame { height: 100%; aspect-ratio: auto; }`를 추가합니다(우측 카드가 PromptBase 높이를 꽉 채움). 비율이 깨져 보이면 기본값 `align-items: center` + 16:10을 유지하세요.
- PromptBase를 CSS 클래스로 감쌀 수 없고 한 줄짜리 HTML 요소라면, `pznx-main` 안에 그 코드를 그대로 넣으면 됩니다.

---

## 3) 인라인 스타일만으로 붙이는 최소 버전 (CSS 칸이 없을 때)

`/ARTICLES`용 — 비율은 16:10 고정:

```html
<div style="width:100%;max-width:960px;margin:0 auto 28px;padding:0 12px;box-sizing:border-box;">
  <iframe src="https://hank3149.github.io/3d-store-grid/passionznews-card/" title="PassionzNews" loading="lazy" style="display:block;width:100%;aspect-ratio:16/10;border:0;background:transparent;"></iframe>
</div>
```

> 데스크톱에서 16:9로 꽉 차게 보이려면 위 1)의 CSS(`@media (min-width:760px)`)를 함께 넣는 것을 권장합니다. 인라인 버전은 카드가 iframe 안에서 세로 가운데 정렬되어 위아래에 투명 여백이 조금 생깁니다.
