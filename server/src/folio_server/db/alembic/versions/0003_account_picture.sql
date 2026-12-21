-- 계정의 Google 프로필 사진 주소. 로그인할 때마다 id_token 의 picture 로 새로 적는다 (없으면 null).
-- 추가만 하는 변경: 옛 copy 는 이 칸을 모른 채 그대로 돈다.
alter table app.accounts add column picture_url text check (picture_url is null or (picture_url like 'https://%' and char_length(picture_url) <= 2048));
