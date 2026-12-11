/* Dual MCU product settings, telemetry and original ring patterns. */
#define SET_PAGES 0x0800F800UL
#define SET_PAGE_BYTES 1024U
#define SET_REC_BYTES 48U
static uint8_t city_idx,city_choice,ring_enabled=1,soft_mute;
static uint8_t ip_octets[4],ip_valid;
static uint8_t settings_error,setting_loaded,settings_pending;
static uint32_t setting_seq,settings_due;
static uint8_t last_settings[36];
static uint8_t status_packet[48];
static uint8_t weather_fresh(void){
    return have_frame&&(uint32_t)(ms-last_rx)<60000&&frame[29]==(0x50|city_idx);
}
static void put16(uint8_t*p,uint16_t v){p[0]=v;p[1]=v>>8;}
static void put32(uint8_t*p,uint32_t v){put16(p,v);put16(p+2,v>>16);}
static uint16_t get16(const uint8_t*p){return p[0]|((uint16_t)p[1]<<8);}
static uint32_t get32(const uint8_t*p){return get16(p)|((uint32_t)get16(p+2)<<16);}
static void settings_capture(uint8_t*b){
    memset(b,0,36);
    b[0]=city_idx;b[1]=clock_face;b[2]=role;b[3]=variant;b[4]=mode;b[5]=speed;
    b[6]=direction>0;b[7]=ring_enabled;b[8]=soft_mute;b[9]=focus_minutes;
    b[10]=alarm_hour;b[11]=alarm_minute;b[12]=alarm_on;b[13]=alarm_repeat;
    b[14]=pose_axis;b[15]=pose_sign;b[16]=(uint8_t)tilt_zero;
    put32(b+18,collection);put16(b+22,focus_count);put32(b+24,focus_total_minutes);
    b[17]=(uint8_t)(alarm_stamp>>8);b[28]=(uint8_t)alarm_stamp;b[29]=audio_mode;b[30]=audio_track;b[31]=audio_volume;
    b[32]=audio_news|(audio_forecast<<1)|(audio_quiet<<2)|(audio_focus_music<<3)|(audio_order<<4);
    b[33]=audio_alarm_tone;b[34]=audio_focus_tone;b[35]=audio_alert_volume;
}
static int settings_valid(const uint8_t*b){
    return b[0]<7&&b[1]<4&&b[2]<4&&b[3]<2&&b[4]<2&&b[5]>=1&&b[5]<=3&&
        b[6]<2&&b[7]<2&&b[8]<2&&b[9]>=1&&b[9]<=60&&b[10]<24&&b[11]<60&&b[12]<2&&b[13]<4&&
        b[14]<2&&b[15]<2&&(int8_t)b[16]>=-20&&(int8_t)b[16]<=20;
}
static void settings_apply(const uint8_t*b){
    city_idx=b[0];clock_face=b[1];role=b[2];variant=b[3];mode=b[4];speed=b[5];
    direction=b[6]?1:-1;ring_enabled=b[7];soft_mute=b[8];focus_minutes=b[9];focus_seconds=60U*focus_minutes;
    alarm_hour=b[10];alarm_minute=b[11];alarm_on=b[12];alarm_repeat=b[13];pose_axis=b[14];pose_sign=b[15];
    tilt_zero=(int8_t)b[16];collection=get32(b+18);focus_count=get16(b+22);focus_total_minutes=get32(b+24);alarm_stamp=(uint16_t)(((uint16_t)(b[17]==0xA6?0xff:b[17])<<8)|b[28]);
    if(b[35]>=25&&b[35]<=100&&b[35]%25==0&&b[29]<=2&&b[30]<6&&b[31]<=100&&b[31]%25==0){audio_mode=b[29];audio_track=b[30];audio_volume=b[31];}
    if(b[35]>=25&&b[35]<=100&&b[35]%25==0){audio_news=b[32]&1;audio_forecast=(b[32]>>1)&1;audio_quiet=(b[32]>>2)&1;audio_focus_music=(b[32]>>3)&1;audio_order=(b[32]>>4)&3;audio_alarm_tone=b[33]&7;audio_focus_tone=b[34]&7;audio_alert_volume=b[35];}
}
static int record_valid(const uint8_t*r){
    return get16(r+46)==0xA53C&&get16(r)==0x534B&&r[2]==1&&settings_valid(r+8)&&crc16(r,44)==get16(r+44);
}
static uint32_t latest_addr(void){
    uint32_t a,best=0,seq=0;const uint8_t*r;
    for(a=SET_PAGES;a<SET_PAGES+2048;a+=SET_PAGE_BYTES){
        unsigned off;
        for(off=0;off+SET_REC_BYTES<=SET_PAGE_BYTES;off+=SET_REC_BYTES){
            r=(const uint8_t*)(a+off);
            if(record_valid(r)&&(!best||(int32_t)(get32(r+4)-seq)>0)){best=a+off;seq=get32(r+4);}
        }
    }
    return best;
}
static void settings_load(void){
    uint32_t a=latest_addr();
    if(a){const uint8_t*r=(const uint8_t*)a;settings_apply(r+8);setting_seq=get32(r+4);setting_loaded=1;}
    settings_capture(last_settings);
}
static int erased_record(uint32_t a){
    unsigned i;const uint16_t*p=(const uint16_t*)a;
    for(i=0;i<SET_REC_BYTES/2;i++)if(p[i]!=0xffff)return 0;
    return 1;
}
static int flash_wait(void){
    uint32_t n=6000000;
    while((FLASH->SR&1)&&--n){}
    return n&&!(FLASH->SR&0x14);
}
static int settings_store(const uint8_t*b){
    uint8_t r[SET_REC_BYTES];uint32_t latest=latest_addr(),base,a,off;
    unsigned i;int ok=1;
    base=latest?(latest&~(SET_PAGE_BYTES-1U)):SET_PAGES;
    for(off=0;off+SET_REC_BYTES<=SET_PAGE_BYTES;off+=SET_REC_BYTES)if(erased_record(base+off))break;
    if(FLASH->CR&0x80){FLASH->KEYR=0x45670123;FLASH->KEYR=0xCDEF89AB;}
    if(FLASH->CR&0x80)return 0;
    FLASH->SR=0x34;
    if(off+SET_REC_BYTES>SET_PAGE_BYTES){
        base=base==SET_PAGES?SET_PAGES+SET_PAGE_BYTES:SET_PAGES;
        FLASH->CR=2;FLASH->AR=base;FLASH->CR|=0x40;
        ok=flash_wait();FLASH->CR=0;off=0;
    }
    a=base+off;memset(r,0xff,sizeof(r));put16(r,0x534B);r[2]=1;
    put32(r+4,setting_seq+1);memcpy(r+8,b,36);put16(r+44,crc16(r,44));put16(r+46,0xA53C);
    if(ok){
        FLASH->CR=1;
        for(i=0;i<SET_REC_BYTES&&ok;i+=2){
            if(get16(r+i)!=0xffff)*(volatile uint16_t*)(a+i)=get16(r+i);
            ok=flash_wait()&&*(const uint16_t*)(a+i)==get16(r+i);
            FLASH->SR=0x20;
        }
    }
    FLASH->CR=0x80;
    if(ok&&record_valid((const uint8_t*)a)){setting_seq++;setting_loaded=1;return 1;}
    return 0;
}
static void settings_tick(void){
    uint8_t b[36];settings_capture(b);
    if(setting_loaded&&!memcmp(b,last_settings,36)){settings_due=0;settings_pending=0;return;}
    if(!settings_due)settings_due=ms+1000;
    if((int32_t)(ms-settings_due)<0)return;
    settings_pending=1;
    if(playing||audio_count(&audio_ch[0])||audio_count(&audio_ch[1])||!(GPIOB->IDR&(1U<<12)))return;
    if(settings_store(b)){memcpy(last_settings,b,36);settings_error=0;settings_pending=0;}else settings_error=1;
    settings_due=ms+5000;
}
static void telemetry_tick(void){
    uint8_t b[48];uint16_t c;unsigned i;
    memset(b,0,sizeof(b));b[0]=0xC3;b[1]=0x3C;b[2]=2;b[3]=city_idx;
    b[4]=(rtc_ok?1:0)|(light_ok?2:0)|(focus_run?4:0)|(focus_done?8:0)|(alarm_on?16:0)|(alarm_active?32:0)|(ring_enabled?64:0)|((muted||soft_mute)?128:0);
    memcpy(b+5,rtc_time,6);put16(b+11,lux);put16(b+13,(uint16_t)focus_seconds);b[15]=focus_minutes;
    b[16]=alarm_hour;b[17]=alarm_minute;b[18]=alarm_repeat;b[19]=page;b[20]=role;b[21]=(uint8_t)tilt;
    b[22]=setting_loaded;b[23]=settings_error|(settings_pending<<1);put32(b+24,setting_seq);put32(b+28,rx_ok);put32(b+32,rx_bad);put32(b+36,rx_overrun);
    b[40]=audio_mode|(audio_news<<2)|(audio_forecast<<3)|(audio_quiet<<4)|(audio_focus_music<<5)|(audio_order<<6);
    b[41]=audio_request;b[42]=audio_track;b[43]=audio_volume;b[44]=audio_request_kind|(audio_alarm_tone<<2)|(audio_focus_tone<<5);b[45]=audio_alert_volume;c=crc16(b,46);put16(b+46,c);
    __disable_irq();for(i=0;i<48;i++)tx_status[i]=b[i];__enable_irq();
}
/* Exact original color and gain patterns, GRB on WS2812. */
static uint8_t ring_previous[24],ring_valid;
static uint16_t ring_dma[256];
static volatile uint32_t ring_dma_done,ring_dma_errors;
static uint8_t ring_dma_active;
static void ring_poll(void){
    if(!ring_dma_active)return;
    if(DMA1->ISR&DMA_ISR_TEIF7){
        DMA1_Channel7->CCR=0;TIM4->DIER=0;TIM4->CCR3=0;ring_dma_active=0;ring_valid=0;ring_dma_errors++;
        DMA1->IFCR=DMA_IFCR_CGIF7;
    }else if(DMA1->ISR&DMA_ISR_TCIF7){
        DMA1_Channel7->CCR=0;TIM4->DIER=0;ring_dma_active=0;ring_dma_done++;
        DMA1->IFCR=DMA_IFCR_CGIF7;
    }
}
static void ring_send(const uint8_t*d){
    unsigned i,j,k=0;
    ring_poll();
    if(cycles_us!=72||ring_dma_active)return;
    if(ring_valid&&!memcmp(ring_previous,d,24))return;
    for(i=0;i<24;i++)for(j=0;j<8;j++)ring_dma[k++]=(d[i]&(0x80>>j))?52:26;
    while(k<256)ring_dma[k++]=0;
    TIM4->CR1=0;TIM4->DIER=0;TIM4->PSC=0;TIM4->ARR=89;
    TIM4->CCMR2=TIM_CCMR2_OC3PE|TIM_CCMR2_OC3M_1|TIM_CCMR2_OC3M_2;
    TIM4->CCER=TIM_CCER_CC3E;
    TIM4->CCR3=0;TIM4->EGR=1;TIM4->SR=0;
    TIM4->CCR3=ring_dma[0];
    DMA1_Channel7->CCR=0;DMA1->IFCR=DMA_IFCR_CGIF7;
    DMA1_Channel7->CPAR=(uint32_t)&TIM4->CCR3;
    DMA1_Channel7->CMAR=(uint32_t)(ring_dma+1);DMA1_Channel7->CNDTR=255;
    DMA1_Channel7->CCR=DMA_CCR7_DIR|DMA_CCR7_MINC|DMA_CCR7_PSIZE_0|DMA_CCR7_MSIZE_0|DMA_CCR7_PL_1|DMA_CCR7_EN;
    TIM4->DIER=TIM_DIER_UDE;TIM4->CR1=TIM_CR1_ARPE|1U;
    memcpy(ring_previous,d,24);ring_valid=1;ring_dma_active=1;
}
static void ring_tick(void){
    static const uint8_t colors[7][3]={{255,155,25},{180,200,255},{15,90,255},{120,25,255},{170,220,255},{100,120,140},{255,185,90}};
    static const uint8_t rain_gain[]={255,140,65,20,20,20,35,80};
    uint8_t out[24],c[3],kind=18,w,env=0;unsigned i,j,g,level=light_ok?clamp_i(13+lux/20,13,76):30;
    unsigned phase=(ms/200)%16,n=0,d,alert=0,dawn=0,seconds,nowsec,alarmsec;
    if(playing&&level>38)level=38;
    if(weather_fresh()&&(frame[4]&4))kind=frame[20];
    if(have_frame&&(uint32_t)(ms-last_rx)<60000&&(frame[4]&1))env=((int8_t)frame[5]>=30?1:0)|(frame[6]>=75?2:0);
    alert=alarm_active||(focus_done&&(uint32_t)(ms-focus_tick)<60000U)||env;
    if(!ring_enabled){memset(out,0,24);ring_send(out);return;}
    w=(kind==0)?0:(kind<=2)?1:(kind<=6)?2:(kind==7||kind==12)?3:(kind<=13)?4:(kind<=17)?5:6;
    if(rtc_ok&&alarm_on){
        seconds=rtc_time[0];nowsec=rtc_time[2]*3600U+rtc_time[1]*60U+seconds;alarmsec=alarm_hour*3600U+alarm_minute*60U;
        d=(alarmsec+86400U-nowsec)%86400U;
        if(d<=300){
            unsigned day=(weekday_now()+(alarmsec<nowsec?1U:0U))%7U;
            if(alarm_repeat==0||alarm_repeat==3||(alarm_repeat==1&&day>=1&&day<=5)||(alarm_repeat==2&&(day==0||day==6)))dawn=300-d;
        }
    }
    if(focus_run)n=(8*focus_seconds+focus_minutes*60-1)/(focus_minutes*60);
    for(i=0;i<8;i++){
        if(alert){c[0]=(ms/500)%2?255:0;c[1]=c[2]=0;g=255;}
        else if(dawn){c[0]=255;c[1]=30+dawn*145/300;c[2]=2+dawn*38/300;level=1+dawn*dawn*37/90000;g=255;}
        else if(focus_run){c[0]=0;c[1]=i<n?200:0;c[2]=i<n?80:0;g=255;}
        else{
            memcpy(c,colors[w],3);d=(i+8-phase%8)%8;
            if(w==3)g=phase<=1?255:35;
            else if(w==2)g=rain_gain[d];
            else if(w==4)g=(i*5+phase*3)%11<3?230:55;
            else if(w==0||w==6)g=80+22*(phase<=8?phase:16-phase);
            else g=d<4?180:85;
        }
        for(j=0;j<3;j++)c[j]=(unsigned)c[j]*g*level/(255U*255U);
        out[i*3]=c[1];out[i*3+1]=c[0];out[i*3+2]=c[2];
    }
    ring_send(out);
}
