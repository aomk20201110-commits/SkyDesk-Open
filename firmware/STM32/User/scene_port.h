/* Original atlas, full map windows and VLSB sprite masks, lossless LZ. */
#include "atlas_packed.h"
static uint8_t map_cache[3072],sprite_cache[1024];
static uint16_t map_id=65535,sprite_id=65535;
static uint8_t variant,mode,speed=2,depth,pose_axis,pose_sign=1;
static int8_t direction=1,tilt,tilt_zero;
static int16_t ax_raw,ay_raw,az_raw;
static int32_t pose_filtered;
static uint16_t scene_pos=64;
static uint32_t collection,collect_until,action_start,visit_until,last_scene;
static uint16_t visit_last=65535;
static uint8_t action_active;
static int min_i(int a,int b){return a<b?a:b;}
static int clamp_i(int v,int lo,int hi){return v<lo?lo:v>hi?hi:v;}
static int mod_i(int v,int m){v%=m;return v<0?v+m:v;}
static int atlas_unpack(unsigned id,uint8_t *out,unsigned cap){
    unsigned i=atlas_offsets[id],end=atlas_offsets[id+1],n=0,j,count,off;
    while(i<end){
        uint8_t t=atlas_data[i++];
        if(t<128){
            count=t+1;if(i+count>end||n+count>cap)return 0;
            for(j=0;j<count;j++)out[n++]=atlas_data[i++];
        }else{
            count=(t&127)+3;if(i+2>end||n+count>cap)return 0;
            off=atlas_data[i]|((unsigned)atlas_data[i+1]<<8);i+=2;
            if(!off||off>n)return 0;
            for(j=0;j<count;j++){out[n]=out[n-off];n++;}
        }
    }
    return n==cap;
}
static int slope(int x,int t){int d=(x-64)*t;return d>=0?(d+32)/64:-((-d+32)/64);}
static void shear(int t){
    int x,y,d,src;
    uint8_t old[8];
    for(x=0;x<128;x++){
        d=slope(x,t);if(!d)continue;
        for(y=0;y<8;y++){old[y]=screen[y*128+x];screen[y*128+x]=0;}
        for(y=0;y<64;y++){src=y-d;if(src>=0&&src<64&&(old[src/8]&(1U<<(src%8))))pixel(x,y,1);}
    }
}
static int ground_offset(int r,int v,int x){
    int a=(x+v*37)%96,b=min_i(a,96-a),c=(x+v*19)%48;
    return (r==0?b/8-3:0)+min_i(c,48-c)/12-1;
}
static void sprite(int y,unsigned ph){
    unsigned p,col,q;const uint8_t *s;
    unsigned id=24+role*4+(role==3?0:mode)*2+(ph%8)/4;
    int k,x,yy;
    if(sprite_id!=id){if(!atlas_unpack(id,sprite_cache,1024))return;sprite_id=id;}
    s=sprite_cache+(ph%4)*256;
    for(p=0;p<4;p++)for(col=0;col<32;col++){
        q=p*32+col;x=48+(direction>0?col:31-col);
        for(k=0;k<8;k++){
            yy=y+p*8+k;
            if(s[q+128]&(1U<<k))pixel(x,yy,0);
            if(s[q]&(1U<<k))pixel(x,yy,1);
        }
    }
}
static void segline(int x,int y,int x2,int y2){
    int dx=x2>x?x2-x:x-x2,dy=y2>y?y-y2:y2-y,sx=x<x2?1:-1,sy=y<y2?1:-1,e=dx+dy,t;
    while(1){pixel(x,y,1);if(x==x2&&y==y2)break;t=2*e;if(t>=dy){e+=dy;x+=sx;}if(t<=dx){e+=dx;y+=sy;}}
}
static void disc_scene(int x,int y,int r,int c){
    int a,b;for(a=-r;a<=r;a++)for(b=-r;b<=r;b++)if(a*a+b*b<=r*r)pixel(x+a,y+b,c);
}
static const uint16_t interests[]={96,402,813,1230,245,587,1010,1406};
static int distance_scene(int x){return mod_i(x-scene_pos+768,1536)-768;}
static void collect_scene(void){
    int i;unsigned n=(role*2+variant)*4;
    for(i=0;i<4;i++)if(!(collection&(1UL<<(n+i)))&&distance_scene(interests[i])>=-16&&distance_scene(interests[i])<=16){collection|=1UL<<(n+i);collect_until=ms+900;break;}
}
static void scene_tick(void){
    uint32_t t=ms;
    int i,d;
    if(scene_pause)return;
    if((uint32_t)(t-last_scene)<100)return;
    last_scene=t;
    if(visit_until&&(int32_t)(visit_until-t)>0)return;
    visit_until=0;
    scene_pos=mod_i(scene_pos+direction*speed*2,1536);phase=(phase+1)%8;
    for(i=0;i<8;i++){
        d=distance_scene(interests[i]);
        if(d>=-4&&d<=4&&visit_last!=interests[i]){visit_last=interests[i];visit_until=t+900;break;}
    }
}
static uint8_t weather_fresh(void);
static int map_window(unsigned id,unsigned off,uint8_t *out,unsigned n,int merge){
    unsigned block,start,k,i;
    while(n){
        block=id*3+off/3072;start=off%3072;k=min_i(n,3072-start);
        if(map_id!=block){if(!atlas_unpack(block,map_cache,3072))return 0;map_id=block;}
        if(merge){for(i=0;i<k;i++)out[i]|=map_cache[start+i];}
        else memcpy(out,map_cache+start,k);
        off+=k;out+=k;n-=k;
    }
    return 1;
}
static void render_scene(void){
    unsigned id=role*2+variant,p,i,j,n=id*4;
    int far=mod_i(scene_pos/4-64,384),near=mod_i(scene_pos-64,1536);
    int y,t=tilt,ph=phase,x,d,a;
    uint32_t elapsed=ms-action_start;
    for(p=0;p<5;p++)if(!map_window(id,p*512+far,screen+p*128,128,0))return;
    if(!map_window(id,2560+near,screen+512,128,1))return;
    for(p=1;p<4;p++)if(!map_window(id,2560+p*1664+near,screen+(p+4)*128,128,0))return;
    if(role==2)t/=2;else if(role==1)t=t*3/5;
    shear(t);
    if(rtc_ok&&(rtc_time[2]>=18||rtc_time[2]<6)){
        disc_scene(105,12,6,1);disc_scene(108,9,5,0);
        for(i=0;i<5;i++)pixel(8+i*23,8+(i*9)%15,1);
    }else{disc_scene(108,12,5,1);}
    if(role==1){
        for(x=-16;x<144;x+=16){y=38+slope(x,t);segline(x,y,x+7,y+1);segline(x+7,y+1,x+15,y);}
        for(i=0;i<8;i++){x=(i*23+phase*2)%128;y=42+(i*9+phase)%17;pixel(x,y,1);pixel(x+1,y-1,1);pixel(x-1,y-1,1);}
    }
    if(have_frame&&(uint32_t)(ms-last_rx)<60000&&(frame[4]&4)&&weather_fresh()){
        unsigned w=frame[20];
        if(w>=3&&w<=13){
            for(i=0;i<16;i++){
                x=(i*19+phase*3+scene_pos)%128;
                y=(i*11+phase*4)%(role==1?38:64);
                pixel(x,y,1);
                if(w<=7)pixel(x-1,y+2,1);
                else{pixel(x-1,y,1);pixel(x+1,y,1);}
            }
        }else if(w==1||w==2||(w>=14&&w<=17)){
            for(i=0;i<2;i++){
                x=(phase+scene_pos/4+i*64)%128;y=16+i*12+slope(x,t);
                disc_scene(x+5,y,4,1);disc_scene(x+10,y-3,5,1);disc_scene(x+16,y,4,1);
            }
        }
    }
    for(i=0;i<8;i++){
        d=distance_scene(interests[i]);x=64+d;if(x<4||x>123)continue;
        if(i<4&&(collection&(1UL<<(n+i))))continue;
        y=(role==1?52:role==2?32:54)+slope(x,t);
        segline(x-3,y,x+3,y);segline(x,y-3,x,y+3);
    }
    if(role==0||role==3)y=25+ground_offset(role,variant,scene_pos);
    else if(role==1)y=29+depth*2+phase%4/2;
    else y=12+phase%4/2;
    if(action_active){
        if(role==0){static const uint8_t jump[]={0,6,11,8,4,0};if(elapsed<450)y-=jump[1+elapsed/90];else action_active=0;}
        else if(role==1){if(elapsed<1000)y-=(int)(104UL*elapsed*(1000-elapsed)/1000000);else action_active=0;}
        else if(role==2){if(elapsed<500)y-=6;else action_active=0;}
        else {if(elapsed<1600)ph=0;else action_active=0;}
    }
    if(visit_until&&(int32_t)(visit_until-ms)>0)ph=0;
    sprite(y,ph);
    if(visit_until&&(int32_t)(visit_until-ms)>0){
        for(i=83;i<102;i++)for(j=7;j<18;j++)pixel(i,j,0);
        segline(83,7,101,7);segline(83,17,101,17);segline(83,7,83,17);segline(101,7,101,17);
        for(a=87;a<99;a+=4)pixel(a,12,1);
    }
    if(collect_until&&(int32_t)(collect_until-ms)>0){
        for(i=0;i<8;i++)pixel(60+i,6+(i%2)*2,1);
        segline(64,2,64,12);segline(59,7,69,7);
    }
}
static void pose_sample(void){
    uint8_t b[6];int32_t x,y,z,h;uint32_t norm;
    if(!mpu_ok||!regread(&i1,0x68,0x3b,b,6)){tilt=0;return;}
    ax_raw=(int16_t)(((uint16_t)b[0]<<8)|b[1]);
    ay_raw=(int16_t)(((uint16_t)b[2]<<8)|b[3]);
    az_raw=(int16_t)(((uint16_t)b[4]<<8)|b[5]);
    x=ax_raw;y=ay_raw;z=az_raw;
    norm=(uint32_t)(x*x)+(uint32_t)(y*y)+(uint32_t)(z*z);
    if(norm<171793449UL||norm>386554921UL)return;
    h=pose_axis?y:x;
    h=clamp_i((int)(h*20/16384),-20,20);
    pose_filtered=(pose_filtered*3+h*16)/4;
    tilt=clamp_i((pose_filtered/16-tilt_zero)*(pose_sign?1:-1),-10,10);
    if(tilt>=-1&&tilt<=1)tilt=0;
}
